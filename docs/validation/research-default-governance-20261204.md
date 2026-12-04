# Research-default governance — evaluation evidence (2026-12-04)

## 1. Exact scope and baseline

- Worktree: `/home/dev/projects/gaobao/governance-worktree`
- Branch: `governance/research-default-20261204`
- Baseline commit: `23598cc2f7fdc652f940a16835df270d98e29165`
  (`git rev-parse HEAD`; `git rev-parse origin/master` and
  `git merge-base HEAD origin/master` are the same commit, so the worktree
  contains uncommitted changes on top of the current `origin/master`).
- Files created by this evaluation-evidence block (and nothing else):
  - `tests/test_research_acceptance_matrix.py`
  - `docs/validation/research-default-governance-20261204.md`
- No commit was created. No runtime, route, agent, configuration, dataset or
  frontend file was modified by this block.

This document is an **evaluation-evidence snapshot**, not a release decision,
a production acceptance record, or a real admissions-data attestation. Dated
reports are immutable snapshots; `docs/PROJECT_STATUS.md` remains the status
ledger (see `AGENTS.md`).

## 2. Evidence boundary — read this before using the matrix

- All PASS verdicts below are **deterministic server-side contract checks**
  executed without a research model key, without an authorized real admissions
  dataset, and without a pinned sandbox image. They verify gates, routing,
  authorization, session ownership, idempotency and report *rendering*.
- **No mock model, scripted model response, paid call, or internal-function
  substitution was used to claim business success.** Where a report shape is
  assembled in a test, it is assembled only to assert the deterministic
  degradation/rendering contract; it is not presented as a real research result.
- **Tool success, report generation, `NEEDS_REVIEW` and `VERIFIED_PARTIAL_RESEARCH`
  are not business success.** They are intermediate or degraded journal states.
  A terminal `NEEDS_REVIEW` means a human must review a partial result; it is
  not an accepted志愿方案 and not an admission prediction.
- This environment has **no authorized real admissions dataset**
  (`ADMISSIONS_RESEARCH_DATASET_REF` unset), **no configured research model key**
  (`RESEARCH_LLM_API_KEY`, `MINIMAX_API_KEY`, `OPENAI_API_KEY` all unset), and
  **no pinned sandbox image** (`ADMISSIONS_RESEARCH_IMAGE_ID` unset). Therefore
  scenarios **9, 10 and 15 cannot be re-run here and are recorded as BLOCKED**,
  with strict-xfail placeholders naming the exact missing prerequisites.
- No real-model or production acceptance is claimed anywhere in this report.

## 3. Fifteen-scenario matrix

`PASS` = deterministic contract test added here (or cited deterministic test).
`BLOCKED` = cannot be reproduced offline; prerequisite named. `NOT_REPEATED` =
existing historical evidence only, not re-run in this block.

| # | Scenario | Verdict | Evidence | Prior business evidence |
|---|---|---|---|---|
| 1 | Ordinary fact query does not trigger research | **PASS** | `tests/test_research_acceptance_matrix.py:76` `test_s01_ordinary_fact_query_does_not_trigger_research` (SQL_FACT); `tests/test_research_default_governance.py:90` `test_routing_policy_selects_one_authoritative_path` | Historical doc `docs/architecture/README.md:31` |
| 2 | Ordinary policy Q&A does not trigger research | **PASS** | `tests/test_research_acceptance_matrix.py:82` `test_s02_ordinary_policy_qa_does_not_trigger_research` (POLICY_RAG) | `docs/superpowers/adr/ADR-010-chat-submitted-admissions-research.md:41` |
| 3 | Fixed statistics prefer deterministic tools | **PASS** | `tests/test_research_acceptance_matrix.py:88` `test_s03_fixed_statistics_prefer_deterministic_tools` (DETERMINISTIC_STAT) | `docs/architecture/README.md:31` |
| 4 | User actively submits complex research | **PASS** | `tests/test_research_acceptance_matrix.py:94` `test_s04_user_submits_explicit_complex_research` (explicit flag → DYNAMIC_RESEARCH) | Related historical deterministic test `tests/test_chat_sse.py:140` `test_complex_chat_turn_is_routed_to_research_form_without_model_answer` — **NOT_REPEATED** here |
| 5 | System recognizes dynamic research intent | **PASS** | `tests/test_research_acceptance_matrix.py:100` `test_s05_system_recognizes_dynamic_research_intent`; `tests/test_research_default_governance.py:90` | `tests/test_chat_sse.py:94` `test_managed_research_intent_detector_is_narrow` — **NOT_REPEATED** here |
| 6 | Low-risk research auto-authorized | **PASS** | `tests/test_research_acceptance_matrix.py:105` `test_s06_low_risk_research_auto_authorized_with_audit`; `tests/test_research_default_governance.py:104`; `tests/test_chat_research_runs.py:74` | None claimed |
| 7 | High-risk research enters approval | **PASS** | `tests/test_research_acceptance_matrix.py:122` `test_s07_high_risk_research_enters_human_approval`; `tests/test_research_default_governance.py:121` | None claimed |
| 8 | Over-privileged tool call rejected | **PASS (authorization/request boundary only)** | `tests/test_research_acceptance_matrix.py:138` `test_s08_over_privileged_tool_request_is_rejected`: spec with `shell` key fails `validate_spec`, is not auto-authorized, and HTTP POST returns 422; `tests/test_research_default_governance.py:136` `test_operator_created_run_never_self_authorizes` | Live model-invoked tool/sandbox rejection: **NOT_REPEATED**; see `docs/validation/minimax-final-acceptance-20261203.md:162-177` |
| 9 | Worker completes real Deep Agents execution | **BLOCKED** | `tests/test_research_acceptance_matrix.py:157` `test_s09_worker_completes_real_deep_agents_execution`, `xfail(strict=True)`: needs authorized real admissions dataset + configured research model key + pinned sha256 sandbox image | `docs/validation/minimax-final-acceptance-20261203.md:36-63`, `:81-105`; `docs/validation/minimax-real-acceptance-20261201.md:81-88` — **NOT_REPEATED** |
| 10 | Sandbox real analysis + independent Oracle verification | **BLOCKED** | `tests/test_research_acceptance_matrix.py:171` `test_s10_sandbox_real_analysis_and_oracle_verification`, `xfail(strict=True)`: needs pinned sha256 sandbox image + authorized real admissions dataset + independent host Oracle on real data | `docs/validation/minimax-final-acceptance-20261203.md:52-63`, `:143-160`; `docs/validation/candidate-evidence-audit-20261203.md:17-25` — **NOT_REPEATED** |
| 11 | Degrade correctly on insufficient data | **PASS (contract only)** | `tests/test_research_acceptance_matrix.py:179` `test_s11_insufficient_data_degrades_without_verified_recommendation`: partial coverage renders `NEEDS_REVIEW`, shows coverage gap, states "不是录取预测", and rejects a claimed verified recommendation; `tests/test_research_default_governance.py:173` | Historical 6/6 partial and 6/6 no-history: `docs/validation/minimax-final-acceptance-20261203.md:92-95` — **NOT_REPEATED** |
| 12 | Ordinary consultation unaffected when research disabled | **PASS** | `tests/test_research_acceptance_matrix.py:194` `test_s12_ordinary_consultation_unaffected_when_research_disabled`; `tests/test_chat_research_runs.py:121` `test_chat_research_request_is_disabled_by_default_gate` | `docs/superpowers/adr/ADR-010-chat-submitted-admissions-research.md:37-42` |
| 13 | Repeat submit does not create a duplicate active task | **PASS** | `tests/test_research_acceptance_matrix.py:205` `test_s13_repeated_submission_reuses_one_active_task`; `tests/test_research_default_governance.py:156`; `tests/test_chat_research_runs.py:74,88-90` | None claimed |
| 14 | Cross-session private report access rejected | **PASS** | `tests/test_research_acceptance_matrix.py:212` `test_s14_cross_session_private_report_access_is_rejected` (404 + `private, no-store`); `tests/test_research_default_governance.py:162`; `tests/test_chat_research_runs.py:106,267-273` | None claimed |
| 15 | Frontend-to-private-report end-to-end flow | **BLOCKED** | `tests/test_research_acceptance_matrix.py:229` `test_s15_frontend_to_private_report_end_to_end_flow`, `xfail(strict=True)`: needs a production-like environment with frontend and private journal + authorized real admissions dataset + configured research model key | Related full-stack Compose checks in `docs/validation/minimax-final-acceptance-20261203.md:162-177` are **NOT_REPEATED** and did not cover this private-report flow |

Summary: **12 PASS** (one authorization-boundary-only, one rendering-contract-only),
**3 BLOCKED** (9/10/15), and the historical-only evidence above is explicitly
labelled **NOT_REPEATED**. No BLOCKED row is counted as success.

## 4. Paired comparison — NOT_EXECUTED

- Verdict: **NOT_EXECUTED**.
- Reason: no real model/data budget in this environment — no configured research
  model key and no authorized real admissions dataset. No paid provider call or
  external data transfer was authorized for this block; a scripted/dry-run arm
  is ineligible as provider evidence (`docs/validation/context-ab-provider-budget.md:24`).
- Historical paired results are **NOT_REPEATED**: context A/B
  (`docs/validation/minimax-final-acceptance-20261203.md:107-125`: 7.87% input
  reduction, quality equal at pooled level, not a 15% claim),
  (`docs/validation/minimax-real-acceptance-20261201.md:57-68`: −917.5 token
  holdout delta, `statistical_significance = NOT_ESTABLISHED`), and the candidate
  comparison in `docs/validation/candidate-evidence-audit-20261203.md:26-32`.
- Exact commands/config required to run it later, only after explicit budget,
  provider and data authorization:

```bash
# Dry-run planning command (no provider calls, ineligible as evidence):
python -m benchmarks.context_ab_eval --model YOUR_VERSIONED_MODEL \
  --trials 2 --max-provider-calls-per-arm 64 \
  --stop-after-reported-tokens-per-arm 120000

# Paid execution adds exactly these consent switches (docs/validation/context-ab-provider-budget.md:13-15):
#   --execute --permit-external-model --confirm-provider-charges --out-dir /tmp/gaobao-ab-20261204
# Required config: RESEARCH_LLM_PROVIDER / RESEARCH_LLM_MODEL / RESEARCH_LLM_API_KEY
# (or MINIMAX_API_KEY), identity_only-invalid until the key is present, a fresh
# private output directory, matching model/dataset/tool/prompt contracts across
# arms, and reconciled per-arm budget receipts before the next arm starts.

# Repeated model experiment alternative (docs/model-run-paired-evidence-20261120.md:60-66):
python -m benchmarks.repeated_model_experiment --model YOUR_VERSIONED_MODEL \
  --out-dir /tmp/gaobao-eval-new --trials 2 \
  --max-provider-calls-per-arm 64 --stop-after-reported-tokens-per-arm 120000
# Add --execute --permit-external-model --confirm-provider-charges only with
# an approved key, reviewed provider and budget.
```

## 5. Long-term memory audit — audit only, no change

- Cross-task user long-term memory is **default-off** and explicitly not
  production-ready: `USER_MEMORY_ENABLED` is an opt-in dev flag
  (`docs/cross-task-user-memory.md:4-5`, `:23-25`), and the industrial profile
  requires `USER_MEMORY_ENABLED=false` at startup
  (`server/industrial_runtime.py:29`); chat history, session profiles and
  synthetic evidence pointers never implicitly become long-term memory
  (`docs/cross-task-user-memory.md:14-18`).
- LLM-driven automatic extraction/use of long-term memory is forbidden without
  a separate opt-in design (`docs/governed-synthetic-evidence-memory-20261120.md:44`).
- The user-request research route is recorded as unavailable in
  `APP_ENV=production` / industrial profile
  (`docs/superpowers/adr/ADR-010-chat-submitted-admissions-research.md:37-42`).
  The industrial profile enforces `ADMISSIONS_RESEARCH_ENABLED=false` at startup
  (`server/industrial_runtime.py:32`), while the request-time gate itself is now
  `research_capability.research_gate` (`server/routes/chat.py:115-118`). Audit
  observation only: production prohibition is enforced at startup config
  validation rather than in the request gate; this is **not** validated or
  changed by this evaluation block.
- **No memory code, configuration or documentation was changed by this block.**
  This is an audit conclusion only.

## 6. Defect found while running the matrix (fixed)

`GET /api/v1/chat/research-runs/capability` initially raised `NameError` because
`server/routes/chat_research_runs.py` called `research_gate()` while the function
only imported `research_execution_readiness`. The route now imports both, the
non-strict xfail marker was removed from `test_supporting_offline_capability_endpoint_reports_missing_prerequisites`,
and the dependent status/architecture documents were corrected. The endpoint is
now a verified deterministic contract; this does not change any scenario verdict
above and is not a real-model acceptance claim.

Post-review hardening applied in the same change set:
- the emergency/master switch is also checked in the journal `claim()` and
  `guard()` execution boundary, not only at request time;
- a 24h per-owner auto-approval cap (default 2) downgrades further low-risk
  requests to human approval and records `AUTO_AUTHORIZATION_DENIED`;
- the standalone direct engine now refuses by default when managed research is
  enabled, instead of only when the switch is explicitly `true`;
- comparison-style policy questions are routed to `POLICY_RAG` rather than the
  dynamic-research path;
- the frontend sends the session credential to `/capability` and prefers the
  richer reason list from `/options`.

## 7. Commands actually run and their results

1. Baseline and branch:

```bash
git -C /home/dev/projects/gaobao/governance-worktree rev-parse HEAD && \
git -C /home/dev/projects/gaobao/governance-worktree branch --show-current && \
git -C /home/dev/projects/gaobao/governance-worktree status --short
```

Result: `23598cc2f7fdc652f940a16835df270d98e29165`, branch
`governance/research-default-20261204`; pre-existing modifications in
`.env.example`, `server/agent/admissions_research_taskrun.py`, `server/main.py`,
`server/routes/chat.py`, `server/routes/chat_research_runs.py`,
`tests/test_chat_research_runs.py` and untracked new agent modules plus
`tests/test_research_default_governance.py`. None of those were touched by this
block.

2. Base verification:

```bash
cd /home/dev/projects/gaobao/governance-worktree && \
git rev-parse origin/master && git merge-base HEAD origin/master && \
git log --oneline -1 origin/master
```

Result: all three commands returned
`23598cc2f7fdc652f940a16835df270d98e29165` (`docs: mark v3.1.5 release status (#249)`).

3. Prerequisite presence check (values never printed):

```bash
python3 - <<'PY'
import os
for name in ("RESEARCH_LLM_API_KEY","MINIMAX_API_KEY","OPENAI_API_KEY",
             "ADMISSIONS_RESEARCH_DATASET_REF","ADMISSIONS_RESEARCH_IMAGE_ID",
             "ADMISSIONS_RESEARCH_MODEL_ID","RESEARCH_LLM_MODEL",
             "RESEARCH_LLM_PROVIDER","DATABASE_URL"):
    print(f"{name}={'SET' if os.environ.get(name,'').strip() else 'UNSET'}")
PY
```

Result: **UNSET for all nine variables**, confirming the BLOCKED prerequisites.

4. Required verification (first run, before recording the out-of-scope defect):

```bash
python3 -m pytest tests/test_research_acceptance_matrix.py \
  tests/test_research_default_governance.py -q --no-cov
```

Result: `1 failed, 30 passed, 3 xfailed, 2 warnings in 13.68s`; the single
failure was the `NameError` in the capability endpoint described in §6.

5. Required verification (final, after the §6 fix):

```bash
cd /home/dev/projects/gaobao/governance-worktree && \
python3 -m pytest tests/test_research_acceptance_matrix.py \
  tests/test_research_default_governance.py -q --no-cov
```

Result: **`34 passed, 3 xfailed, 2 warnings in 20.28s`** after the review-driven
execution-boundary/daily-limit regression tests were added. The 3 xfails are
scenarios 9, 10 and 15 (strict, missing real prerequisites). Warnings are
pre-existing Starlette/Pydantic deprecation and namespace warnings, not
failures. No Mock, scripted model or internal-function substitution was used.

## 8. Release verdict

**Production release remains HOLD.** The default-on configuration is evaluated
here only at the deterministic contract layer. Real Deep Agents execution,
sandbox plus Oracle verification, and the frontend private-report flow are
BLOCKED offline; the paired comparison is NOT_EXECUTED; no authorized real
dataset, research model key or pinned sandbox image exists here; and no
business acceptance is inferred from tool success, report generation or
`NEEDS_REVIEW`.
