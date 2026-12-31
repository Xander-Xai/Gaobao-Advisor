# Semantic Request Routing (TypeSafe Jev)

> **Status:** Implemented · **Production readiness:** not claimed
> **Scope:** `POST /api/v1/chat` request-intent routing
> **Source of truth:** `server/agent/jev_routing.py`, `server/agent/research_routing.py`,
> `server/routes/chat.py`, ADR-011
> **Related:** [ADR-011](../superpowers/adr/ADR-011-default-jev-semantic-routing.md) ·
> [Architecture](./README.md) · [Privacy](../../PRIVACY.md) · [Security](../../SECURITY.md)

## 1. Summary

Chat requests are classified into seven routes. The deterministic seven-path
classifier in `server/agent/research_routing.py` is the baseline, the fallback,
and the owner of evidence and scheduling gates.

When `TYPESAFE_API_KEY` is configured, `server/agent/jev_routing.py` becomes the
**default first-pass semantic router**: every eligible chat message gets one
bounded TypeSafe Jev request that returns a typed `Choice` (route), a companion
`Noul` (does the message clearly fit a route?), and a `Score` (intent clarity).
The decision is accepted only when code-owned gates pass. Any timeout, transport
error, malformed response, low gate value, quota/budget denial or open circuit
breaker falls back to the deterministic classifier.

Jev is a **judgment input, not an authority boundary**. It cannot choose
`REFUSE` or `CLARIFY`, cannot bypass the research capability/authorization
lifecycle, and cannot introduce `DYNAMIC_RESEARCH` after the consultation graph
has run.

## 2. Goals and non-goals

### Goals

- Improve semantic routing on Chinese admissions questions where keyword regex
  families overlap (policy comparison vs research plan, fact query vs policy,
  statistics vs fact).
- Preserve deterministic behavior and fail-closed degradation when the provider
  is unavailable, slow, uncertain, over budget, or disabled.
- Keep the external call bounded, observable, auditable and privacy-minimized.
- Keep `REFUSE`, `CLARIFY`, security scanning and the managed research
  lifecycle unchanged in authority.

### Non-goals

- No replacement of the seven-path deterministic classifier contract.
- No second research engine, queue, journal or tool executor.
- No model access to tools, sandbox, SQL, credentials or session tokens.
- No new runtime dependency beyond existing `httpx`, and no external calls in
  CI or tests (transport is injected with `httpx.MockTransport`).
- No claim of measured Chinese accuracy, production validation or cost savings.

## 3. Design principles

1. **Deterministic baseline first.** `classify_request()` always produces the
   fallback route before Jev is considered.
2. **Model proposes, code decides.** Jev returns probabilities; Python owns
   route membership, thresholds, precedence, evidence gates and scheduling.
3. **Fail closed to a safe route.** Every failure path lands on deterministic
   routing, never on a guessed route or an unverified answer.
4. **Minimum data egress.** Only the user message and a whitelisted `scene`
   label are sent. No session id, token, history, profile or account data.
5. **Explicit operator control.** A configured key enables the layer by default;
   `GAOBAO_ROUTING_JEV_ENABLED=false` disables it; the industrial profile always
   disables it.
6. **Observability by default.** Every turn exposes `route_source` on the final
   SSE `done` event and a low-cardinality Prometheus counter.

## 4. Request lifecycle

```mermaid
flowchart TD
    A["POST /api/v1/chat"] --> B["HTTP middleware: injection scan + sanitize"]
    B --> C["_sse_generator: TaskBudget(consultation)"]
    C --> D["classify_chat_request"]
    D --> E["classify_request: deterministic baseline"]
    E --> F{"is_research_request explicit?"}
    F -->|yes| G["Use deterministic route, no Jev call"]
    F -->|no| H{"Jev enabled? key set, flag not false, not industrial"}
    H -->|no| G
    H -->|yes| I["one POST /v1/systemone via amodel_call"]
    I --> J{"code gate: route, confidence, fit, clarity"}
    J -->|pass| K["route_source = jev"]
    J -->|reject / error| L["route_source = jev_fallback, deterministic route"]
    G --> M{"route == DYNAMIC_RESEARCH?"}
    K --> M
    L --> M
    M -->|yes| N["security_scan_node -> research_gate -> form prompt"]
    M -->|no| O["LangGraph consultation preparation graph"]
    O --> P["post-graph deterministic reclassify + reconcile_post_graph_decision"]
    P --> Q{"hard gates"}
    Q -->|REFUSE / CLARIFY| R["keep terminal deterministic route"]
    Q -->|semantic POLICY_RAG without RAG evidence| S["REFUSE"]
    Q -->|otherwise| T["effective semantic or deterministic route"]
    N --> U["SSE done: route, route_source, metrics"]
    R --> U
    S --> U
    T --> U
```

Pre-graph routing happens after the HTTP injection check and inside the same
consultation `TaskBudget` used by the later candidate/rewrite/finalize steps.

## 5. Route catalog and ownership

| Route | Deterministic classifier may select | Jev `Choice` option | Scheduling effect |
|---|---|---|---|
| `SQL_FACT` | yes | yes | deterministic consultation graph |
| `POLICY_RAG` | yes | yes (requires RAG evidence post-graph) | deterministic consultation graph |
| `DETERMINISTIC_STAT` | yes | yes | deterministic consultation graph |
| `PERSONALIZED_GRAPH` | yes | yes | deterministic consultation graph |
| `DYNAMIC_RESEARCH` | yes | yes (pre-graph only) | bypasses graph; research gate + structured form |
| `CLARIFY` | yes (profile / boundary) | no | deterministic graph follow-up |
| `REFUSE` | yes (policy + no evidence) | no | terminal bounded refusal, no model draft |

Deterministic `classify_request()` precedence remains:

```text
DYNAMIC_RESEARCH (explicit or regex, unless policy comparison)
  -> REFUSE (policy + rag_evidence is False)
  -> POLICY_RAG
  -> DETERMINISTIC_STAT
  -> SQL_FACT
  -> CLARIFY (profile incomplete)
  -> PERSONALIZED_GRAPH
```

Jev sees the five operational labels plus `none`. `CLARIFY` and `REFUSE` are
intentionally excluded because they express deterministic state/evidence facts,
not semantic intent.

## 6. Provider contract

### Request

`POST https://api.typesafe.ai/v1/systemone` (Bearer `TYPESAFE_API_KEY`):

```json
{
  "model": "jev-1.16.0",
  "state": {
    "message": "<raw user message>",
    "scene": "gaokao"
  },
  "questions": {
    "route": {
      "type": "choice",
      "instructions": "Classify the admissions consultation route...",
      "criteria": {
        "SQL_FACT": "...",
        "POLICY_RAG": "...",
        "DETERMINISTIC_STAT": "...",
        "PERSONALIZED_GRAPH": "...",
        "DYNAMIC_RESEARCH": "...",
        "none": "..."
      }
    },
    "fits_route": { "type": "noul", "instructions": "..." },
    "clarity": { "type": "score", "instructions": "...", "criteria": ["...", "...", "..."] }
  }
}
```

`scene` is normalized to `gaokao` / `kaoyan` / `career` / `general`; any other
value becomes `general`. The response contributes `choice`, `confidence`,
`noul`, `score` and `model`; provider `usage` is settled into the shared LLM
governor and turn budget.

### Acceptance gate (defaults)

| Signal | Requirement | Environment override | Default |
|---|---|---|---|
| Route choice | one of the five operational labels | — | not `none` |
| Choice confidence | `>=` threshold | `GAOBAO_ROUTING_JEV_MIN_CONFIDENCE` | `0.85` |
| Companion `fits_route` Noul | `>=` threshold | `GAOBAO_ROUTING_JEV_MIN_FIT` | `0.70` |
| `clarity` Score | `>=` threshold | `GAOBAO_ROUTING_JEV_MIN_CLARITY` | `1.0` |
| HTTP timeout | seconds | `GAOBAO_ROUTING_JEV_TIMEOUT_SECONDS` | `2.5` (range 0.5–10) |
| Model | pinned model id | `GAOBAO_ROUTING_JEV_MODEL` | `jev-1.16.0` |

Invalid numeric env values are logged and fall back to defaults. The circuit
breaker is intentionally code-owned: three consecutive transport/shape failures
open it for 60 seconds; a valid response or successful request resets it.

## 7. Failure and degradation matrix

| Condition | External call | Effective route | `route_source` |
|---|---|---|---|
| No `TYPESAFE_API_KEY` | none | deterministic | `deterministic` |
| `GAOBAO_ROUTING_JEV_ENABLED=false/0/no/off` | none | deterministic | `deterministic` |
| Industrial profile | none | deterministic | `deterministic` |
| Explicit `is_research_request` | none | deterministic | `deterministic` |
| Choice `none` or low confidence/fit/clarity | one call | deterministic | `jev_fallback` |
| Unknown route label, bad shape, invalid JSON | one call | deterministic | `jev_fallback` |
| Timeout, DNS/TLS error, HTTP 4xx/5xx, provider 429 | one call attempted | deterministic | `jev_fallback` |
| Governor quota rejection or exhausted `TaskBudget` | none | deterministic | `jev_fallback` |
| Breaker open | none | deterministic | `jev_fallback` |
| Post-graph deterministic `REFUSE`/`CLARIFY` | n/a | deterministic terminal | `jev_fallback` if Jev was attempted |
| Semantic `POLICY_RAG` with `rag_evidence is not True` | n/a | `REFUSE` | `jev_fallback` |
| Semantic `DYNAMIC_RESEARCH` after graph ran | n/a | deterministic | `jev_fallback` |

The breaker counts only transport and response-contract failures; a valid but
uncertain answer does not open it. Governor/budget admission is checked before
any HTTP request is made.

## 8. Post-graph reconciliation

After the consultation graph, the deterministic classifier is re-run with
`profile_complete`, `knowledge_query` and `rag_evidence`. Then
`reconcile_post_graph_decision()` applies:

1. Deterministic `REFUSE` / `CLARIFY` stay terminal.
2. A semantic `DYNAMIC_RESEARCH` is discarded (research scheduling only happens
   before the graph).
3. A semantic `POLICY_RAG` requires `rag_evidence is True`; otherwise `REFUSE`.
4. Any other gated semantic route replaces the deterministic label.
5. If the final route differs from the pre-graph semantic route, `route_source`
   is downgraded to `jev_fallback`; otherwise it remains `jev`.

This keeps the observable source aligned with the route actually used.

## 9. Observability and operations

### SSE contract

The final `done` event includes:

```json
{
  "type": "done",
  "route": "POLICY_RAG",
  "route_reason": "jev semantic route (confidence=0.93)",
  "route_source": "jev",
  "path": "LLM_FIRST_PASS",
  "engine": "llm_draft"
}
```

`route_source` values: `deterministic`, `jev`, `jev_fallback`.

### Metrics

- `chat_route_total{path}` — effective route label.
- `chat_route_source_total{source}` — routing layer that produced the decision.

Suggested operator checks (thresholds are operational policy, not measured SLOs):

```promql
# Jev fallback ratio
sum(rate(chat_route_source_total{source="jev_fallback"}[5m]))
  /
sum(rate(chat_route_source_total[5m]))

# Route distribution including the research entry
sum by (path) (increase(chat_route_total[1h]))
```

Logs contain exception class names and configuration variable names only — not
user text, prompts, API keys or provider response bodies.

### Runbook

- **Enable:** set `TYPESAFE_API_KEY`; Jev is on by default. Restart API.
- **Disable without deploy:** set `GAOBAO_ROUTING_JEV_ENABLED=false`, restart.
  Deterministic routing is fully functional.
- **Provider outage:** breaker opens after 3 failures; all turns continue on
  deterministic routing with `route_source=jev_fallback`.
- **Tighten quality:** raise `GAOBAO_ROUTING_JEV_MIN_CONFIDENCE` /
  `MIN_FIT` / `MIN_CLARITY` and compare `route_source` distributions.
- **Rollback code:** revert the `jev_routing.py` integration; no database
  migration or stored state is involved. The additive `done.route_source` field
  can remain ignored by older clients.

## 10. Security and privacy

- **Default-on when keyed, explicit opt-out.** The API key is the operator's
  authorization to send message text to TypeSafe; `PRIVACY.md` and `SECURITY.md`
  record the processing path.
- **Data minimization.** Only `{message, scene}` leaves the service. Session
  capabilities, history, profile slots, SQL results and RAG chunks never do.
- **No logging of payload.** Warnings contain only exception type; config
  warnings contain only variable names.
- **Bounded admission.** The call goes through `amodel_call` (`provider=typesafe`,
  `operation=chat_routing`) and the turn `TaskBudget`; quota/budget rejection
  prevents the HTTP request.
- **No permission from the model.** `DYNAMIC_RESEARCH` still requires
  `research_gate()` and the existing authorization lifecycle; Jev never creates
  a TaskRun, calls a tool, or authorizes a provider/budget action.
- **Industrial profile.** `industrial_enabled()` disables Jev regardless of
  configuration.

## 11. Before and after

| Dimension | Before | After |
|---|---|---|
| Classification | deterministic regex precedence only | Jev first pass (when keyed), deterministic fallback |
| Trigger | every message → rules | every eligible message → one bounded Jev call |
| Failure behavior | n/a | deterministic route, `jev_fallback` |
| Route authority | rules + evidence gates | rules as fallback + hard gates; gated Jev may override semantic label |
| Research scheduling | deterministic `DYNAMIC_RESEARCH` only | gated Jev may select `DYNAMIC_RESEARCH` pre-graph; gate/authorization unchanged |
| Hard gates | `REFUSE`/`CLARIFY`, policy evidence, research gate | unchanged and explicitly enforced after graph |
| Observability | `chat_route_total{path}` | plus `done.route_source` and `chat_route_source_total{source}` |
| External dependency | none | optional TypeSafe API only when key is configured |

## 12. Testing and verification

Deterministic, offline tests (no external calls):

- `tests/test_jev_routing.py` — default-on with key, explicit disable, payload
  minimization, thresholds, timeout/HTTP errors, breaker, reconciliation,
  SSE `route_source` and metric.
- `tests/test_jev_routing_governance.py` — governor admission/settlement, quota
  and budget rejection, malformed responses, unknown-label breaker handling,
  explicit research override, env mapping, scene bounds, source downgrade.

Last local verification (2026-12-31, synthetic/mocked provider):

```text
pytest tests/ --tb=short -q  ->  2360 passed, 67 skipped, 3 xfailed
coverage                    ->  78.15%
ruff 0.16.10 check/format   ->  changed Python files pass
```

Live TypeSafe evaluation is **NOT_RUN**: no commissioned key was used in this
repository verification. Thresholds and Chinese accuracy need calibration on a
labelled fixture set before making quality claims.

## 13. Alternatives considered

| Option | Why not chosen |
|---|---|
| Deterministic regex only | brittle on overlapping policy/research/fact phrasings |
| Free-form LLM prompt classifier | uncalibrated, harder to parse, higher latency/cost, no probability gate |
| Jev only, no deterministic fallback | fails open on provider outage / bad calibration; loses hard evidence gates |
| Ambiguity-only Jev (previous phase) | fewer calls but most chat turns stayed on rules; operator asked for default semantic routing |
| Jev for research scheduling/execution | would cross authorization boundary; Jev only proposes a route, never authorizes |

## 14. References

- [ADR-011: Default-on fail-closed TypeSafe Jev semantic routing](../superpowers/adr/ADR-011-default-jev-semantic-routing.md)
- [ADR-010: Chat-submitted admissions research](../superpowers/adr/ADR-010-chat-submitted-admissions-research.md)
- [Privacy: external model and telemetry processing](../../PRIVACY.md)
- [Security: handling credentials and data](../../SECURITY.md)
- `server/agent/jev_routing.py`
- `server/agent/research_routing.py`
- `server/routes/chat.py`
- `server/services/llm_call_guard.py`
- TypeSafe docs: <https://docs.typesafe.ai/introduction/quickstart> ·
  <https://docs.typesafe.ai/primitives/choice> ·
  <https://docs.typesafe.ai/confidence>
- Reference projects: <https://github.com/riceball-tw/ai-router> ·
  <https://github.com/BillionsBobby/JevRouter> ·
  <https://github.com/swarna04/jev-routing> ·
  <https://github.com/vercel-labs/jev-ai-sdk-form-router>
