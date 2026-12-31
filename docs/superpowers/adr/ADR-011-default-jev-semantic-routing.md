# ADR-011: Default-on fail-closed TypeSafe Jev semantic routing

**Status:** Accepted (implemented)
**Date:** 2026-12-31
**Amends:** ADR-010 (the statement that request classification is not an LLM classifier now describes the default path only)

## Context

`POST /api/v1/chat` classifies each request with the deterministic seven-path
policy in `server/agent/research_routing.py`. That policy encodes evidence and
scheduling constraints (a policy question without RAG evidence is `REFUSE`;
`DYNAMIC_RESEARCH` enters the research gate; profile completeness is owned by
the graph). Its regex families overlap on real messages: a policy comparison
such as “比较两所学校在平行志愿中的录取规则” can look like a research plan,
while a fact query containing a knowledge keyword can look like policy.

TypeSafe's Jev is a System One decision model returning typed `Choice`, `Noul`
and `Score` answers with calibrated probabilities. Reference implementations
(`riceball-tw/ai-router`, `BillionsBobby/JevRouter`, `swarna04/jev-routing`,
`vercel-labs/jev-ai-sdk-form-router`) keep the model as a probability hint and
keep policy, thresholds, permissions and fallback in code. The repository
constraints still apply: deterministic evidence gates are authoritative, external
provider calls require an operator-supplied credential and bounded admission,
industrial/offline paths must not call out, and no second engine or research
lifecycle is introduced.

## Decision

Add `server/agent/jev_routing.py` as the default first-pass semantic router for
chat requests when a TypeSafe API key is configured, with the deterministic
seven-path policy as fallback and hard-gate owner.

- **Default-on with an explicit kill switch.** When `TYPESAFE_API_KEY` is
  configured, Jev is called by default; `GAOBAO_ROUTING_JEV_ENABLED=false` (or
  `0` / `no` / `off`) disables it. Without a key, in the industrial profile, or
  in tests/CI with no key, no request leaves the process and deterministic
  `classify_request` is the route.
- **Per-message semantic pass.** Every eligible chat message gets one gated Jev
  classification (not only regex-conflicting messages); explicit
  `is_research_request` callers bypass Jev.
- **One bounded request.** One `POST /v1/systemone` asks a `Choice` over the
  five operational labels plus `none`, a companion `Noul` (“does it clearly fit
  a route?”), and a `Score` for intent clarity. State contains only the user
  message and a whitelisted scene (`gaokao` / `kaoyan` / `career` / `general`),
  never session ids, tokens, history or profile fields.
- **Code-owned gates and fallback.** Confidence, fit and clarity thresholds are
  environment-configurable. Unknown labels, `none`, low gate values, timeouts,
  transport errors, quota/budget denial and malformed responses fall back to the
  deterministic route. A small circuit breaker stops repeated transport/shape
  failures. The call goes through the shared `amodel_call` governor seam and the
  turn `TaskBudget`; usage is settled from the provider response.
- **No hard-gate override.** `REFUSE` and `CLARIFY` stay terminal. Post-graph, a
  semantic `POLICY_RAG` requires verified RAG evidence (`rag_evidence is True`)
  or becomes `REFUSE`; a semantic `DYNAMIC_RESEARCH` is never introduced after
  the graph ran. Research capability, security scan and approval lifecycle are
  unchanged. Before the graph, a gated semantic route may select the research
  entry prompt; it never creates a TaskRun or authorizes execution.
- **Observability.** The final SSE `done` carries `route_source`
  (`deterministic` / `jev` / `jev_fallback`) and
  `chat_route_source_total{source}` counts the source. Raw user text is not
  logged.

## Consequences

- A configured deployment sends every eligible chat message (message text and
  whitelisted scene only) to TypeSafe by default; operators must review
  TypeSafe's privacy, residency and cost terms before supplying a key. CI and
  keyless deployments still make no external calls.
- Semantic classification can improve policy/research/fact routing without
  weakening the deterministic evidence gates or the research approval boundary.
- Thresholds, the model ID and breaker behavior still need calibration on
  Chinese labelled fixtures; this ADR does not claim measured accuracy or
  production validation.
- Adds a default-on external provider surface (TypeSafe) documented in
  `PRIVACY.md`, `SECURITY.md`, `.env.example` and the architecture overview.

## Related

- [ADR-010](ADR-010-chat-submitted-admissions-research.md) — research request
  lifecycle and deterministic seven-path policy
- [ADR-006](ADR-006-adr-process.md) — ADR process
- `server/agent/jev_routing.py`, `PRIVACY.md`, `SECURITY.md`
