# LLM Resource Governance

Status (v3.2.1): **IMPLEMENTED / INTEGRATED / VERIFIED** for a local engineering
test quota, including the Research Worker image and one real-model research task
on `RedisBackend`. `PRODUCTION_VALIDATED` remains **not claimed** (no real
provider quota contract or invoice reconciliation).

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
`gaobao:llm:v1:<provider>:conc`; the prefix and provider label are fixed, so the
API and the Research Worker share one quota whenever they use the same
`REDIS_URL` and provider. The pinned worker dependency set includes
`redis==8.1.0` and `Dockerfile.research-worker` checks its import. Settlement
carries the acquire window on the lease so actual provider usage reconciles
against the same TPM key even when a call crosses a minute boundary.

## Redis outage policy

- `local_fallback` (default for dev/standard): fall back to an in-process
  limiter with the same numeric limits so one instance stays bounded. Shared
  quota across replicas cannot be enforced during the outage; the degradation
  is logged and recorded as `decision="fallback"` with the bounded reason in
  `detail`.
- `fail_closed` (forced by the industrial profile): refuse admission. Callers
  already degrade safely (chat → deterministic template, judge → unscored,
  optional summarisation → skipped). Redis is *required* when
  `GAOBAO_LLM_GOVERNOR_BACKEND=redis` or failure mode is `fail_closed`: a missing
  driver, missing/invalid `REDIS_URL` or a failed startup ping selects a
  rejecting `fail_closed` backend instead of silently using `LocalBackend`.
  A runtime Redis error under a required backend is reported as
  `reason="redis_unavailable"` and no local bypass occurs. Startup rejections
  are recorded as `decision="fail_closed"`.

## Metrics

`llm_governor_requests_total{provider,decision,detail}`,
`llm_governor_rejected_total{provider,reason}`,
`llm_governor_concurrency{provider}`,
`llm_governor_backend_errors_total{backend}`,
`llm_governor_quota_violations_total{provider}` (must stay 0). Relevant decision
labels include `admitted` (`detail` is `redis`/`local`), `rejected`, `fallback`,
`fail_closed`, `backend_error` and `settle_error`.

## Test evidence

Local engineering test quota, deterministic:

- `tests/test_llm_governor.py` — local RPM/TPM/concurrency, disable, task budget,
  guard admission, plus fail-closed startup, missing client, runtime outage,
  explicit dev fallback and same-window Redis settlement.
- `tests/test_llm_governor_redis.py` — two governor instances sharing Redis.
- `scripts/validate_llm_governor_two_process.py` — two **separate OS processes**,
  now labelled `api` and `worker`, with lease-release evidence. Measured run
  (`--rpm 5 --per-process 10 --tags api,worker`): 20 requests, **5 admitted, 15
  rejected, 0 quota violations**, both `backend=redis`, both
  `concurrency_after_release=0`; provider `twoproc-f25adba75b`; quota kind
  `LOCAL_ENGINEERING_TEST_QUOTA`.
- `scripts/validate_governor_fail_closed.py` — deterministic startup/runtime
  outage checks, 5/5 passed; no provider key or network required.
- Worker image rebuilt from the pinned lock: `redis 8.1.0`, `ping True`,
  governor `backend redis required True`.
- `benchmarks/research_redis_governor_e2e.py` — sanitized formal-entry single
  real-model task. One v3.2.1 run reached `VERIFIED_RESEARCH` with 8 calls, all
  admitted with `detail=redis`, 0 rejected, 0 settle errors, 0 concurrency after
  settlement; a probe recorded TPM `100 → 130` on the acquire-window key.
  The v3.2.0 complex-research evidence used `LocalBackend` and is historical;
  it must not be reported as RedisBackend validation.

## Boundaries

- The quotas are operator-supplied test values, not a purchased provider plan.
- Token settlement uses the provider's own usage object when present; a missing
  usage is counted as an admitted call, never as invented tokens.
- No billing reconciliation is claimed.
