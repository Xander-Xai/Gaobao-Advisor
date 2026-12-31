# ADR-010: Chat-submitted, operator-approved admissions research

- **Status:** Accepted
- **Date:** 2026-11-25
- **Amended:** 2026-12-04 — the request route is default-on when configured; a
  deterministic low-risk auto-authorization policy and a bounded in-process
  supervisor were added. The amendment was merged as PR #250 (squash `1aa7b17`)
  and was not published as a release tag; it does not change the production or
  real-data verdict.
- **Amended:** 2026-12-31 — a default-on-when-keyed, fail-closed TypeSafe Jev
  semantic layer is the first-pass classifier per
  [ADR-011](ADR-011-default-jev-semantic-routing.md), with deterministic
  `classify_request` as fallback and hard-gate owner. The evidence/research
  gates remain authoritative.
- **Context:** Issue #204 asked for Deep Agents research to be reachable from the
  formal consultation experience. The architecture freeze keeps ordinary chat
  deterministic and prevents a user turn from silently triggering model spend,
  private-data access, or sandbox execution.

## Decision

The Chat UI may submit an explicit, structured admissions research request to
`POST /api/v1/chat/research-runs`. The endpoint authenticates the existing
session capability, binds ownership to a one-way session identifier, and writes
the request to the existing private admissions research journal. The server
supplies the configured dataset, model, image, and authorization reference;
the caller cannot choose those privileges. The existing independent operator
approval, worker, Deep Agents engine, SQL evidence checks, sandbox policy,
receipt verifier, cancellation and report lifecycle remain authoritative.

Public `POST /api/v1/chat` uses an explicit seven-path policy
(`server/agent/research_routing.py`): `SQL_FACT`, `POLICY_RAG`,
`PERSONALIZED_GRAPH`, `DETERMINISTIC_STAT`, `DYNAMIC_RESEARCH`, `CLARIFY` and
`REFUSE`. Only `DYNAMIC_RESEARCH` is a research request; a RAG failure selects
`REFUSE` and is never promoted into the research harness. A match suppresses
the consultation graph, SQL/RAG business lookups, free-form model response
generation and the separate paid quality-judge call for that turn, after the
existing security scan. It emits a `research_intent` SSE event with a
conservative instruction and explicit reasons when the capability is not ready.
The Chat UI opens the structured form when the capability gate passes; the gate
(`server/agent/research_capability.py`) reports missing configuration rather
than fabricating a result. The classifier does not extract school/major scope,
create a TaskRun, or authorize a provider call; users must confirm a bounded
scope through the form. Simple factual questions retain the existing
deterministic consultation/SSE path. Submitting a request does not call a
provider: a deterministic server-side policy either auto-authorizes a low-risk
scope (`AUTO_AUTHORIZED`, approver `auto_policy:v1`, with an audit row in the
same transaction) or leaves it `PENDING_APPROVAL` for independent operator
approval. A bounded in-process supervisor
(`server/agent/research_supervisor.py`) consumes only approved runs through the
trusted `execute_approved` path. Status SSE reports journal states without
fabricated percentages. Reports remain session owner-bound, name the authorized
dataset reference, and contain verified aggregates rather than model-authored
advice or raw SQL rows.

The user-request route is available by default in a standard configured runtime:
`ADMISSIONS_RESEARCH_ENABLED` and `ADMISSIONS_RESEARCH_USER_REQUESTS_ENABLED`
default to `true`, with an emergency stop defaulting to `false`. Missing data
reference, journal, model, pinned sandbox image, approval policy or credential
yields explicit reasons and no result. The industrial profile requires the
master switch to be `false` at startup. None of this is a production, real-data
or real-model acceptance claim. Simple facts remain on the deterministic SQL
path. No second Harness, queue, journal, task state machine, or persistence
lifecycle is introduced.

## Consequences

- A Chat user can request a bounded two-school/one-major historical comparison
  and observe the existing TaskRun's real approval/execution/terminal state.
- Low-risk scopes are auto-authorized by a deterministic server policy; all
  other scopes remain in the operator queue for independent maker-checker
  approval. Every decision is auditable through
  `GET /api/v1/chat/research-runs/{run_id}/authorization-audit`.
- The in-process supervisor executes only approved runs, in bounded batches,
  using the existing lease and execution path; operator CLI/dispatcher remain
  available for controlled runs.
- The fallback request classification is deterministic and rule/policy-based.
  A default-on-when-keyed, fail-closed Jev semantic layer is governed by ADR-011,
  falls back to deterministic rules, and cannot bypass the deterministic
  evidence gates, research capability gate or authorization lifecycle. Ambiguous
  free-text requests are never converted into task specifications; the caller
  must provide the explicit supported scope.
- Real-data authorization, provider budget approval, privacy review, and
  production deployment remain separate release gates. The capability is on by
  default only when configured; production remains HOLD.

## Verification

`tests/test_chat_sse.py` covers the deterministic intent boundary and verifies
that a detected complex request bypasses free-form generation and the separate
quality-judge model call. Frontend tests cover attaching the intent event to the
right assistant turn and opening the request form.
`tests/test_chat_research_runs.py` exercises session ownership, idempotency,
capability/approval behavior, operator queue visibility, and the
submission-to-authorization-to-worker-to-private-report lifecycle against the
existing journal with a deterministic injected controller.
`tests/test_research_default_governance.py` covers the capability gate,
seven-path classifier including RAG-failure refusal, low-risk auto-authorization
and audit contract, and the bounded supervisor. In the 2026-12-04 local worktree
these suites ran together: **26 passed**. Frontend tests exercise the Chat form,
intent-event expansion, and operator queue. These tests do not call a real
model or establish real-data accuracy; this environment has no research model
key, pinned sandbox image or authorized real admissions data, so fresh real
acceptance is `BLOCKED` and production HOLD is unchanged.
