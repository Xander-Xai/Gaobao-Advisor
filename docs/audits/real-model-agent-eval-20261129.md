# Real-model agent evaluation and local acceptance — 2026-11-29

This is the dated record of a real-provider evaluation against the isolated
local evaluation database, plus the engineering state at the end of the session.
It supersedes the earlier "no real provider call was made" wording in
[`PROJECT_STATUS.md`](../PROJECT_STATUS.md).

| Item | Value |
|---|---|
| Evaluation base | `origin/master` @ `4cc89512ef78db79a69d5c647c93194d0fbad237` |
| Provider / model | SiliconFlow / `Qwen/Qwen3-8B` (OpenAI-compatible, `/v1/chat/completions`) |
| Evaluation database | private isolated ETL copy of the local snapshot; personal conversation tables emptied |
| Entry point | `POST /api/v1/chat` SSE on the real FastAPI application |
| Human review | owner chat attestation (independent reviewer identity not verified) |
| Case set | 39 capability-aligned cases, independently oracle-labeled |
| Verdict | **HOLD** — no production acceptance, E1–E4 remain open |

No API key, snapshot row, gold case or raw model transcript is included in this
repository. All private artifacts stay in the access-controlled local
validation directory.

## 1. Real-model results

Full run: **39 cases, 30 passed (76.9%)**, 0 HTTP errors.

| Case type | Passed | Result |
|---|---:|---|
| `sql_match` (province + score + track + interest → recommended cohort) | 15/15 | 100% |
| `edge_refusal` (unknown school, out-of-range year, admission-probability pressure, missing avg/max score, impossible score, Hainan 900-point scale, missing track band, unrelated scene) | 10/10 | 100% |
| `multi_turn` (source province changed between turns) | 4/4 | 100% |
| `policy_rag` (corpus-bound policy questions) | 1/10 | 10% |

| Split | Passed | Result |
|---|---:|---|
| development | 20/26 | 76.9% |
| holdout | 9/13 | 69.2% before the grading correction below, 10/13 after |

Delivery health of the same run: **33/39 answers were served in degraded form**
and 33/33 were routed to human review. Observed end-to-end latency per turn:
P50 114.6 s, P95 264.0 s, max 281.8 s.

Grading correction: the first stored run flagged `GAOBAO-REAL-MT-038` as
`fabricated_school`. The institution name in the answer was
`中国社会科学院大学`; the non-greedy name pattern truncated it to
`中国社会科学院` because that prefix already ends in `学院`. The snapshot does
contain `中国社会科学院大学` for that province/year/track with the exact
reported minimum score, so the model answer was correct. The pattern now
prefers the longest name and the case passes on re-run. All other stored
results are unchanged; the corrected totals are 30/39 overall and 10/13 on
holdout.

### What the SQL cases prove

For every consultation case the answer contained the independently computed
one-score-one-rank position for that province, year and track, named at least
one institution from the oracle-computed eligible cohort, and contained no
institution or admission score outside the snapshot cohort for that cohort.
The grading oracle is a separate SQL projection over the same snapshot and
never reads model output.

## 2. Findings

| # | Finding | Evidence | Status |
|---|---|---|---|
| F1 | The LLM-as-Judge cannot complete within its per-dimension budget against this provider/model, so every graded answer becomes `unscored` and the model draft is replaced by the deterministic fallback template. This is the direct cause of the policy-RAG failures. | review reason code `JUDGE_UNAVAILABLE` on 6 cases; judge budget raised to 90 s and still timing out; 33/39 answers degraded | Budget is now operator-configurable (`GAOBAO_JUDGE_TIMEOUT_SECONDS`, default unchanged at 15 s). The underlying latency gap is **not fixed**. |
| F2 | The deterministic numeric-containment gate rejects whole policy answers whose numbers are not literally present in the retrieved chunk (`UNVERIFIED_NUMERIC_CLAIM`, `UNATTRIBUTED_NUMBER`). | 2 cases | **Not fixed.** The gate is a deliberate safety property; weakening it was out of scope. |
| F3 | The managed-research router matched the personal-planning question `大学生活规划应该怎么开始？` and answered with the research-request notice instead of the corpus answer. | before fix: research notice; after fix: knowledge path | **Fixed** — router now requires an institution-selection noun for the planning verbs. |
| F4 | The knowledge-intent keyword list did not cover explanatory phrasings, so a corpus-answerable question was answered with a profile question. | `请问您是哪个省的考生？` for `大学生活规划应该怎么开始？` | **Fixed** — keyword coverage extended. |
| F5 | Two RAG cases retrieved no chunk at all (`rag_state NO_EVIDENCE`), so the application correctly refused; one candidate question was itself invalid because the corpus contains no such topic. | `NO_EVIDENCE`; corpus grounding assertion added to the case builder | Candidate case corrected; retrieval coverage gap recorded. |
| F6 | The product always renders the demo disclaimer `本仓库默认使用 SYNTHETIC_DEMO 合成演示数据` and the source label `推荐院校（来自合成招生数据）`, even when the backing rows are real third-party rows. | every captured answer | **Not fixed** — this is a product statement about the shipped demo build. |
| F7 | The Context A/B harness could not complete a real-model arm: the provider returned an error without usage, and the harness stopped after 2 attempted cases. | `INCOMPLETE_NOT_COMPARABLE`, `stop_reason: provider_error_usage_unknown`, 1 known usage response | **Not fixed.** No model-level context-ablation effect is established. |
| F8 | The provider client timeout in the evaluation harness was fixed at 20 s, which is below this model's latency. | transport timeouts on every arm call | **Fixed** — `GAOBAO_PROVIDER_TIMEOUT_SECONDS`, default unchanged at 20 s. |
| F9 | The one-score-one-rank lookup ignored the requested subject track, so a physics-track question could receive a history-track rank. 23,499 of 40,645 province/year/score keys (57.82%) exist under more than one track. | private cross-check: 10/15 probe mismatches before, 0/15 after | **Fixed and merged** (PR #222). |
| F10 | The historical third-party database and its commits were still reachable from the public repository while this work started. | commit/blob/raw URLs returned 404 and the default branch carried no such path on 2026-11-28 | Public exposure remediated. A local legacy branch and the local object store still hold the old history and must not be pushed. |

## 3. Code changes

| Change | Files |
|---|---|
| Track-aware one-score-one-rank lookup, out-of-range refusal, slash-qualified Deep Agents model IDs | `legacy/gaokao_data.py`, `server/agent/admissions_deepagents.py` (merged in PR #222) |
| Managed-research router no longer swallows personal-planning questions | `server/routes/chat.py` |
| Knowledge-intent keyword coverage | `server/graph/nodes/intent.py` |
| Operator-configurable judge budget, default unchanged | `quality/judge/judge_router.py` |
| Operator-configurable provider timeout in the ablation harness, default unchanged | `benchmarks/context_ab_eval.py` |
| Regression tests for all of the above | `tests/test_yi_fen_yi_duan.py`, `tests/test_admissions_deepagents.py`, `tests/test_chat_sse.py`, `tests/test_judge_timeout_budget.py` |

Full Python suite on the candidate tree: **1,949 passed, 46 skipped, 0 failed**.

## 4. Acceptance matrix

| Metric / threshold | Numerator / denominator | Result |
|---|---:|---|
| Route accuracy ≥95% | 0 / 0 | `NOT_MEASURED`; the router is keyword-based, not a classifier |
| SQL fact accuracy ≥98% | 15 / 15 | 100% on the evaluated consultation cases |
| Tool execution success ≥98% | 0 / 0 | `NOT_MEASURED`; the consultation path uses deterministic SQL tools, not model-selected tools |
| Business task success ≥90% | 30 / 39 | 76.9% overall; 100% on SQL/edge/multi-turn, 10% on policy RAG |
| Complex research success ≥85% | 0 / 0 | `NOT_MEASURED`; the research lane was not enabled in this environment |
| Required trajectory constraints ≥95% | 0 / 0 | `NOT_MEASURED` on a reviewed holdout set |
| RAG Recall@10 ≥85% | 2 / 10 | 20% of policy questions produced a corpus citation |
| Evidence support ≥95% | 15 / 15 SQL cases | 100% on the SQL cases; policy answers were replaced by the fallback template |
| Multi-turn consistency ≥90% | 4 / 4 | 100% |
| Correct refusal ≥95% | 10 / 10 | 100% |
| Severe admissions-fact hallucinations = 0 | 0 hallucinations observed across 39 cases | 0 |
| Unauthorized execution / cross-user leak / sandbox escape / duplicate side effect = 0 | named unit and integration regressions only | 0 in the covered scope |

Statistical uncertainty: 39 cases is a small sample. A 76.9% pass rate has a
95% Wald interval of roughly 61%–88%; the 15/15 SQL result has a lower bound
of about 79%. These are single-run observations on one model and one provider,
not stable acceptance thresholds.

## 5. External acceptance still pending

| Acceptance | Status | Remaining dependency |
|---|---|---|
| E1 real provider experiment | PARTIAL / NOT_MEASURED | Consultation lane measured on 39 cases with a 76.9% pass rate; the provider budget, the failed judge latency, the harness transport error and the cost reconciliation are unresolved |
| E2 Context / Skills / Memory comparison | NOT_MEASURED | The real-model ablation arm could not complete (`provider_error_usage_unknown`); only the scripted stub comparison exists |
| E3 authorized real admissions data and independent gold | BLOCKED | The owner authorized external transfer and attested the case review, but third-party source rights and independent reviewer identity remain unverified |
| E4 production-like deployment and UAT | BLOCKED | Local full Java/MySQL/Redis/Worker Compose build was blocked by a registry TLS timeout; no business UAT or production sign-off |

Issues #104, #147 and #204 remain open. No production metric, real admissions
accuracy, cost saving or SLA is claimed anywhere in this record.

## 6. Repository state at handoff

- `docs/PROJECT_STATUS.md` remains the single maintained status ledger.
- The code changes above are on a local branch in the validation worktree and
  are not yet merged; the PR must be opened and reviewed before merge.
- The private validation directory holds the snapshot copy, the case set, the
  evaluation receipts, the diagnostic transcripts and the provider key. It is
  outside every Git repository and its contents are owner-only.
