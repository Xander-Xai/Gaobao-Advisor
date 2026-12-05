# Research transport-failure analysis — 2026-12-06 (Phase 1.4)

Scope: classify the five retained historical Research failures and audit the
*current* worktree (`final-b-lite-20261206`, baseline `8e91f74`) for genuine
reliability defects. This document records code/test evidence only. No real
model call, no Docker sandbox and no real admissions data was used for this
phase.

## 1. Inputs and evidence boundary

Retained aggregate evidence:

- `docs/validation/minimax-final-acceptance-20261203.md:92` —
  complete research `19/24 = 79.2%`.
- `:93` — complete research among provider-reachable attempts `19/19 = 100%`.
- `:96` — external provider failures `(connection/timeout)` = `5/24`.
- `:97` — `25` attempts with complete usage; the five connection failures stay
  `unknown`, **not zero**.
- `:99` — latency p50/p95/max `43.47 s / 64.81 s / 120.15 s`.
- `:103-104` — “The five failures were provider transport errors before a
  verified result; no failure was removed from the denominator.”
- `docs/validation/minimax-real-acceptance-20261201.md:16` — the research
  provider single-request timeout was configured at **120 s**
  (`GAOBAO_PROVIDER_TIMEOUT_SECONDS`).

Per-attempt exception codes, request ids and raw provider error bodies for the
five failures were **not retained in Git**. Only the aggregate categories,
usage-completeness split and latency distribution survive. Any claim below is
bounded to what those aggregates support.

## 2. Classification of the five failures

| Count | Class | Evidence | Confidence |
|---:|---|---|---|
| 5 | **Provider transport failure before a verified result** (network disconnect / timeout) | The acceptance record labels them *connection/timeout* (`:96`) and *provider transport errors before a verified result* (`:103`); the five attempts have no usage object (`:97`, `unknown`, not `0`), which matches a call that never received a provider response | High (category) |
| ≥1 of 5 | **Timeout at the configured 120 s ceiling** | Max latency `120.15 s` (`:99`) sits on the exact `120 s` research timeout (`minimax-real-acceptance-20261201.md:16`) | Medium (sub-type) |
| remainder | **Connection reset / DNS / TLS disconnect** | Same transport class; a pre-response failure yields no usage. Exact subtype not retained | Undeterminable (sub-type) |

Explicitly **not** supported by the evidence:

| Candidate class | Why excluded |
|---|---|
| HTTP 429 / 5xx rate-limit or provider overload | Provider-reachable attempts completed `19/19` (`:93`); no rejected governor admission or retry storm is recorded, and a 429/5xx would normally still produce an HTTP response/error code that the acceptance record would not group as an unknown-usage connection failure |
| Provider payload / schema error | A payload error returns a provider response and would not explain the unknown-usage split (`:97`) |
| Worker lifecycle (task stuck `RUNNING`, lost lease) | Host-finalized submissions `25` (`:100`); the failure was *before* a verified result, and lease expiry is recorded as a terminal journal state, not counted as a provider attempt |
| Governor quota exhaustion | The provider-reachable rate is `100%` (`:93`); no quota rejection is claimed |
| Sandbox / harness state (`unverified_finish`, Oracle mismatch) | Those are counted separately: partial `6/6`, no-history refusal `6/6` (`:94-95`); the five failures are pre-result transport errors |
| Determinable sub-type of each individual failure | Per-attempt error codes were not retained |

**Conclusion:** all five are provider transport failures (network disconnect or
timeout) that occurred before any verified result. At least one coincides with
the 120 s request timeout; the remaining individual sub-types cannot be
separated from the retained aggregate evidence and are recorded as
*undeterminable*, not guessed.

## 3. Current-code audit and fixes

The audit targeted missing timeouts, unbounded retries, unretried
429/5xx/timeouts, retry storms, lease/task state after failure, CAS races,
governor fail-open behaviour and cancellation fencing.

### 3.1 Real defects found and fixed

1. **Transient connection/timeout errors were never retried** in the shared
   helper, and `504` was missing from the retryable set.
   - Baseline: `server/agent/llm_reliability.py` retried only
     `{429, 500, 502, 503}` and only when an integer `status_code` existed.
     `openai.APIConnectionError` / `APITimeoutError` carry no status and were
     re-raised on the first attempt — the exact class of the five historical
     failures.
   - Fix: `server/agent/llm_reliability.py:35` adds `504`;
     `:103` `is_retryable_error()` recognises named transport errors
     (`APIConnectionError`, `APITimeoutError`, `httpx` connect/read timeouts,
     builtin `ConnectionError`/`TimeoutError`).

2. **Retry budget was caller-controlled and unbounded.**
   - Baseline: `retry_api_call(max_retries=...)` honoured any value, so a
     misconfigured caller could loop indefinitely; there was no wall-clock cap.
   - Fix: `server/agent/llm_reliability.py:34` adds `HARD_MAX_RETRIES = 4`;
     `:226` clamps every request; `:80` adds an operator-bounded wall-clock
     budget (`GAOBAO_LLM_RETRY_MAX_ELAPSED_SECONDS`, default 60 s, max 600 s)
     and both retry loops stop before crossing it (`:244`, `:305`).
   - Retry-After is still honoured and capped (`bounded_retry_delay`,
     `max_retry_after_seconds`), so a hostile/stale hint cannot stall a worker.

3. **The real Deep Agents provider path had no retry at all.**
   - Baseline: `GovernedChatOpenAI._generate` / `_agenerate` called the provider
     once per attempt (`max_retries=0` on the SDK), so a single connection reset
     or timeout failed the whole paid run even though the lease was still valid.
   - Fix: `server/agent/governed_chat_model.py:51-88` routes `_generate` through
     `retry_call` and `_agenerate` through `retry_api_call`. Each retry
     re-enters `model_call`, so the retry is admitted by the shared governor
     again instead of bypassing quota. Streaming is intentionally left
     unretried (a partially consumed stream cannot be safely replayed).

4. **A process interrupt could leave a paid research task `RUNNING`.**
   - Baseline: `_execute_approved_under_lock` caught `Exception` but not
     `BaseException`, so `KeyboardInterrupt` / `CancelledError` / `SystemExit`
     skipped `journal.finish` and left the run `RUNNING` until the 600 s lease
     expired.
   - Fix: `server/agent/admissions_research_taskrun.py:715-723` finalizes the run
     as `FAILED` (releasing the lease) before re-raising the interrupt. Ordinary
     exceptions still finish `FAILED` with `research_execution_failed`.

### 3.2 Defects audited and found already correct (no change)

- **Governor fail-closed** (`server/services/llm_governor.py:315-334`):
  `failure_mode=fail_closed`, `backend=redis`, a missing Redis driver, invalid
  URL or failed ping all select `FailClosedBackend`; runtime Redis errors are
  re-raised as `LLMQuotaExceeded("redis_unavailable")` (`:393`) and never switch
  to `LocalBackend`.
- **Cancellation fencing** (`admissions_research_taskrun.py`): `cancel()` clears
  the lease atomically; every `guard()` re-reads state/lease, so a cancelled
  run cannot publish a result. The model loop checks the guard before each
  provider call via `LeaseMiddleware.before_model` and the tools check it
  before/after SQL/sandbox work.
- **Lease/CAS**: `claim`/`guard`/`finish` use `BEGIN IMMEDIATE` and a per-attempt
  lease token; an expired or cancelled worker cannot commit (already covered by
  the existing journal tests).
- **TaskRun synthetic store**: `claim` terminalizes exhausted recovery budgets
  and `finish` is fenced by `lease_token` (`server/agent/taskrun_store.py`).
- **Catalog read**: already uses per-request socket timeouts plus an overall
  10 s cooperative deadline (`server/agent/catalog_research_adapter.py`).

### 3.3 Behaviour left intentionally bounded (not changed)

- Retrying a *read* timeout is bounded by the wall-clock budget, so a 120 s
  read timeout cannot be retried into a multi-minute loop. No unbounded provider
  waiting or mock/local substitution is introduced.
- Streaming responses are not retried (would duplicate/partially replay tokens).
- The synthetic TaskRun supervisor's remote provider cancellation remains
  explicitly unconfirmed; this is documented, not silently claimed.

## 4. Deterministic tests

File: `tests/test_research_reliability_20261206.py` (no network, no model, no
Docker). It asserts:

- 429 and 5xx (including 504) retried with backoff, then success;
- retry count hard-capped even when a caller requests 999;
- a zero wall-clock budget refuses further retries, and a simulated 120 s
  timeout is not retried once the default 60 s budget is spent;
- connection/timeout class errors are retryable, non-retryable errors are not;
- the sync `retry_call` retries a timeout and never falls back on a 4xx;
- `GovernedChatOpenAI._generate` retries a transient 503 three attempts total;
- governor rejects with `redis_unavailable` under `fail_closed`, including a
  mid-run Redis outage, and never switches to local;
- a provider failure ends the run `FAILED` with `lease=NULL`, `deadline=NULL`;
- a `KeyboardInterrupt` releases the lease instead of leaving `RUNNING`;
- cancellation fences the next provider call.

Command:

```bash
cd /home/dev/projects/gaobao/final-b-lite-20261206
REDIS_URL=redis://127.0.0.1:16379/0 \
DATABASE_URL=sqlite:////tmp/researchC_<unique>.db \
python3 -m pytest tests/test_research_reliability_20261206.py -q \
  --no-cov --override-ini addopts='' -p no:cacheprovider
```

Result: **13 passed**.

Related regression suites also re-run green: `test_llm_reliability.py`,
`test_llm_retry_after.py`, `test_llm_governor.py`,
`test_admissions_research_taskrun.py` (**90 passed** together with the new
file); `test_admissions_deepagents.py` + `test_native_taskrun_harness.py`
(**17 passed, 2 skipped**); `test_llm_governor_redis.py` against the test Redis
(**3 passed**).

## 5. Unresolved / blocked

- The exact per-attempt error codes for the five historical failures are not in
  Git, so the timeout-vs-connection-reset split stays *undeterminable*.
- Real-provider re-execution was out of scope (no real model calls in this
  phase). The stated effect on the historical `19/24` rate is **not measured**;
  these fixes provide bounded retry/lease behaviour, not a claimed new pass rate.
- Production remains **HOLD**; provider quota, invoice, real admissions data and
  UAT are still external gates.
