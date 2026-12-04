# LLM Resource Governance

Status: **IMPLEMENTED / INTEGRATED** for a local engineering test quota.
`PRODUCTION_VALIDATED` remains **not claimed** (no real provider quota contract
or invoice reconciliation).

## What it governs

Every real provider attempt is admitted through one seam,
`server/services/llm_call_guard.py`, which reserves quota *before* the call and
settles actual usage *after* it:

| Call path | Seam |
|---|---|
| Chat candidate (sync + async) | `model_call` / `amodel_call` in `server/graph/nodes/llm_node.py` |
| Judge | `amodel_call` in `quality/judge/judge_router.py` |
| Deep Agents planner/subagent (`ChatOpenAI`) | `GovernedChatOpenAI` in `server/agent/governed_chat_model.py` |
| Chat repair / memory summariser / embeddings | callable through the same guard (bounded by the same policy) |

Retry loops are unchanged: each retry re-enters the guard, so a retry is a fresh
admission and cannot bypass quota. The sync chat SDK client is pinned to
`max_retries=0` so SDK retries no longer compound with the business retry loop.

## Shared dimensions

`server/services/llm_governor.py` enforces, per provider:

- requests per minute (RPM),
- tokens per minute (TPM, reserved before and reconciled after),
- maximum in-flight concurrency (lease with TTL so a crashed worker reclaims),

with `TaskBudget` (`server/agent/task_budget.py`) adding a per-task ceiling on
model-call count, total tokens and deadline.

Redis is shared by all API/worker replicas. One Lua script performs the atomic
admit/deny. Keys: `gaobao:llm:v1:<provider>:{rpm,tpm}:<window>` and
`gaobao:llm:v1:<provider>:conc`.

## Redis outage policy

- `local_fallback` (default for dev/standard): fall back to an in-process
  limiter with the same numeric limits so one instance stays bounded. Shared
  quota across replicas cannot be enforced during the outage; this is recorded
  by `llm_governor_backend_errors_total`.
- `fail_closed` (forced by the industrial profile): refuse admission. Callers
  already degrade safely (chat → deterministic template, judge → unscored,
  optional summarisation → skipped).

## Metrics

`llm_governor_requests_total{provider,decision,detail}`,
`llm_governor_rejected_total{provider,reason}`,
`llm_governor_concurrency{provider}`,
`llm_governor_backend_errors_total{backend}`,
`llm_governor_quota_violations_total{provider}` (must stay 0).

## Test evidence

Local engineering test quota, deterministic:

- `tests/test_llm_governor.py` — local RPM/TPM/concurrency, disable, task budget,
  guard admission.
- `tests/test_llm_governor_redis.py` — two governor instances sharing Redis.
- `scripts/validate_llm_governor_two_process.py` — two **separate OS processes**.
  Measured run (`--rpm 5 --per-process 10`): 20 requests, **5 admitted, 15
  rejected, 0 quota violations**; provider `twoproc-61693773a4`; quota kind
  `LOCAL_ENGINEERING_TEST_QUOTA`.

## Boundaries

- The quotas are operator-supplied test values, not a purchased provider plan.
- Token settlement uses the provider's own usage object when present; a missing
  usage is counted as an admitted call, never as invented tokens.
- No billing reconciliation is claimed.
