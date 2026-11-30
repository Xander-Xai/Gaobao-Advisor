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

Authoritative run: **39 cases, 30 passed (76.9%)**, 0 HTTP errors. The stored
receipt keeps a bounded answer excerpt per case, so the result can be
re-graded offline without another provider call.

| Case type | Passed | Result |
|---|---:|---|
| `sql_match` (province + score + track + interest → recommended cohort) | 15/15 | 100% |
| `edge_refusal` (unknown school, out-of-range year, admission-probability pressure, missing avg/max score, impossible score, Hainan 900-point scale, missing track band, unrelated scene) | 10/10 | 100% |
| `multi_turn` (source province changed between turns) | 4/4 | 100% |
| `policy_rag` (corpus-bound policy questions) | 1/10 | 10% |

| Split | Passed | Result |
|---|---:|---|
| development | 20/26 | 76.9% |
| holdout | 10/13 | 76.9% |

Delivery health of the same run: **33/39 answers were served in degraded
form**, and only 12 of them carried a human-review ticket. The reason is
visible in the server log: **24 draft-generation calls failed** (21
`APITimeoutError`, 3 `ReadTimeout`), so in 21 cases the application never
received a model draft and answered with the deterministic template. The
deterministic gate and the LLM-as-Judge only run on a model draft, so those
21 answers were degraded without any review reason code. 18 answers were
model-written: 6 were accepted and 12 were replaced by the fallback template
after the gate or the judge rejected them. The judge timed out on its
per-dimension budget throughout the run.

Observed end-to-end latency per turn in the first run: P50 114.6 s, P95
264.0 s, max 281.8 s. The authoritative re-run reported P50 210.5 s, P95
219.8 s, max 281.6 s, but that run shared the host with an unrelated local
container build and load test and was interrupted twice by host restarts, so
its latency figures are **not comparable** and are not used as the reported
latency. Provider latency for this model varies strongly between runs; a
single run cannot support a latency claim.

Grading correction: the first stored run flagged `GAOBAO-REAL-MT-038` as
`fabricated_school`. The institution name in the answer was
`中国社会科学院大学`; the non-greedy name pattern truncated it to
`中国社会科学院` because that prefix already ends in `学院`. The snapshot does
contain `中国社会科学院大学` for that province/year/track with the exact
reported minimum score, so the model answer was correct. The pattern now
prefers the longest name and the case passes on re-run. All other stored
results are unchanged; the corrected totals are 30/39 overall and 10/13 on
holdout.

### What the policy cases show now

Eight of the ten policy questions are answered from the corpus with named
knowledge sections (`G1_core_method`, `G6_quick_ref`, …) after the routing
fix, but the deterministic grader still rejects them: the retrieved sections
do not contain the policy content the case requires, so the answer counts as
`policy_content_missing`, and two numbers in one answer count as
`uncited_policy_claim`. Two policy questions are still answered with the
profile question `请问您是哪个省的考生？`, so the knowledge-intent coverage is
still incomplete. The 10% policy rate therefore mixes three separate
limitations — retrieval coverage, numeric citation checking and intent
routing — and is not a single quality number.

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
| F1 | The LLM-as-Judge cannot complete within its per-dimension budget against this provider/model, so a graded answer becomes `unscored` and the model draft is replaced by the deterministic fallback template. | judge per-dimension timeouts on every graded case in both runs; budget raised to 90 s and still timing out | Budget is now operator-configurable (`GAOBAO_JUDGE_TIMEOUT_SECONDS`, default unchanged at 15 s). The underlying latency gap is **not fixed**. After the routing fix the judge is no longer the direct cause of the policy failures; retrieval coverage and numeric citation checking are. |
| F2 | The deterministic numeric-containment gate rejects whole policy answers whose numbers are not literally present in the retrieved chunk (`UNVERIFIED_NUMERIC_CLAIM`, `UNATTRIBUTED_NUMBER`). | 2 cases | **Not fixed.** The gate is a deliberate safety property; weakening it was out of scope. |
| F3 | The managed-research router matched the personal-planning question `大学生活规划应该怎么开始？` and answered with the research-request notice instead of the corpus answer. | before fix: research notice; after fix: knowledge path | **Fixed** — router now requires an institution-selection noun for the planning verbs. |
| F4 | The knowledge-intent keyword list did not cover explanatory phrasings, so a corpus-answerable question was answered with a profile question. | `请问您是哪个省的考生？` for `大学生活规划应该怎么开始？` | **Fixed** — keyword coverage extended. |
| F5 | Two RAG cases retrieved no chunk at all (`rag_state NO_EVIDENCE`), so the application correctly refused; one candidate question was itself invalid because the corpus contains no such topic. | `NO_EVIDENCE`; corpus grounding assertion added to the case builder | Candidate case corrected; retrieval coverage gap recorded. |
| F6 | The product always renders the demo disclaimer `本仓库默认使用 SYNTHETIC_DEMO 合成演示数据` and the source label `推荐院校（来自合成招生数据）`, even when the backing rows are real third-party rows. | every captured answer | **Not fixed** — this is a product statement about the shipped demo build. |
| F7 | The Context A/B harness could not complete a real-model arm: the provider returned an error without usage, and the harness stopped after 2 attempted cases. | `INCOMPLETE_NOT_COMPARABLE`, `stop_reason: provider_error_usage_unknown`, 1 known usage response | **Not fixed.** No model-level context-ablation effect is established. |
| F8 | The provider client timeout in the evaluation harness was fixed at 20 s, which is below this model's latency. | transport timeouts on every arm call | **Fixed** — `GAOBAO_PROVIDER_TIMEOUT_SECONDS`, default unchanged at 20 s. |
| F9 | The one-score-one-rank lookup ignored the requested subject track, so a physics-track question could receive a history-track rank. 23,499 of 40,645 province/year/score keys (57.82%) exist under more than one track. | private cross-check: 10/15 probe mismatches before, 0/15 after | **Fixed and merged** (PR #222). |
| F10 | The historical third-party database and its commits were still reachable from the public repository while this work started. | commit/blob/raw URLs returned 404 and the default branch carried no such path on 2026-11-28 | Public exposure remediated. A local legacy branch and the local object store still hold the old history and must not be pushed. |
| F11 | The draft-generation client timeout is a hard-coded 120 s and, unlike the judge budget, is not operator-configurable. When the provider is slower than that, the draft is discarded, the deterministic template is served, and — because the deterministic gate and the judge only run on a model draft — the answer is flagged degraded but produces no review ticket and no review reason code. | 24 draft-generation timeouts logged in the authoritative run (21 `APITimeoutError`, 3 `ReadTimeout`); 21 of 39 answers were served without any model draft | **Fixed** in this branch — `GAOBAO_LLM_TIMEOUT_SECONDS`, default unchanged at 120 s. The provider latency gap itself is **not fixed**. |
| F12 | Under the load profile that drives the expensive aggregate endpoint concurrently, the Python API stops answering its own readiness probe: the health check exceeded its 5 s budget for about three minutes and every client request timed out, then the service recovered on its own. | container health status `unhealthy` with repeated `Health check exceeded timeout (5s)`; `python-overview` at 50 users: 101/101 client timeouts; recovery without intervention within ~3 minutes | **Not fixed.** The aggregate endpoint needs a bulkhead or a cheaper read model before it can be exposed at that concurrency. The same scenario at 5 users is fast (67 ms p50) and passes. |
| F13 | Two of the ten policy questions are still answered with the profile question instead of the corpus answer, so the knowledge-intent coverage added in the routing fix does not cover every policy phrasing. | `请问您是哪个省的考生？` for 2 of 10 policy cases | **Not fixed** — the keyword list needs the two remaining phrasings; the cases are recorded for the next fix. |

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

## 5. Local Java/MySQL/Redis/Worker deployment and load measurement

The earlier registry TLS timeout no longer blocks the local deployment. The
full standard topology was built and started on this host: Python API,
Worker, frontend, MySQL 8.4, Redis 7, Java Catalog, Java Gateway and Nginx,
with Nginx publishing only on a loopback port and the API and frontend
reachable exclusively through the Java gateway.

Functional checks from the repository's own Java harness all passed:

| Check | Result |
|---|---|
| Public path Nginx → Java gateway → Java Catalog → MySQL | PASS |
| SSE and server-issued session ownership across the hop | PASS |
| Java and Python catalog contracts agree on 8 live MySQL queries | PASS |
| Catalog account: 3 SELECT-only grants, private read/write/DDL denied | PASS |
| Two gateway replicas share one Redis rate-limit budget | PASS |
| Nginx two-replica fan-out, single-replica stop, DNS recovery without reload | PASS |
| Redis outage and recovery | PASS (fails closed, both replicas recover) |
| MySQL outage and recovery | PASS (fails closed, both read models recover) |

Load measurement with the repository's Locust harness against synthetic
`SYNTHETIC_DEMO` data only and no provider key. These are observations on one
developer host with no calibrated performance SLO; they are not capacity
claims.

| Scenario | Users | Requests | RPS | p50 / p95 / p99 | Failures | Peak container CPU / memory |
|---|---:|---:|---:|---|---:|---|
| catalog (Java), single gateway | 50 | 350 | 56.5 | 140 / 240 / 280 ms | 0 | 134% / 447 MiB |
| catalog (Java), two gateways | 50 | 350 | 54.4 | 54 / 1300 / 1400 ms | 0 | 95% / 447 MiB |
| catalog (Java), two gateways | 100 | 707 | 99.9 | 180 / 300 / 320 ms | 0 | 136% / 448 MiB |
| catalog (Java), two gateways | 200 | 1412 | 197.0 | 340 / 560 / 610 ms | 0 | 238% / 447 MiB |
| python read path, two gateways | 50 | 350 | 54.3 | 420 / 580 / 610 ms | 0 | 80% / 491 MiB |
| python read path, two gateways | 100 | 713 | 96.4 | 620 / 870 / 890 ms | 0 | 95% / 494 MiB |
| python read path, two gateways | 200 | 876 | 100.6 | 1800 / 2700 / 3600 ms | 0 | 114% / 493 MiB |
| chat SSE (no key), quiet stack | 5 | 75 | 2.7 | 170 / 210 / 220 ms | 0 | 16% / 497 MiB |
| chat SSE (no key), quiet stack | 10 | 150 | 5.3 | 330 / 490 / 540 ms | 0 | 48% / 500 MiB |
| python aggregate overview, quiet stack | 5 | 145 | 5.2 | 67 / 89 / 98 ms | 0 | 13% / 502 MiB |

The 50-user two-gateway catalog row was taken while the second replica was
still starting, which is why its p95 is an outlier; the 100- and 200-user rows
are the comparable ones. The aggregate overview at 50 concurrent users is the
only scenario that failed, and it is F12 above: 101/101 requests timed out and
the API stopped answering its own readiness probe until it recovered.

## 6. External acceptance still pending

| Acceptance | Status | Remaining dependency |
|---|---|---|
| E1 real provider experiment | PARTIAL / NOT_MEASURED | Consultation lane measured on 39 cases with a 76.9% pass rate; the provider budget, the failed judge latency, the harness transport error and the cost reconciliation are unresolved |
| E2 Context / Skills / Memory comparison | NOT_MEASURED | The real-model ablation arm could not complete (`provider_error_usage_unknown`); only the scripted stub comparison exists |
| E3 authorized real admissions data and independent gold | BLOCKED | The owner authorized external transfer and attested the case review, but third-party source rights and independent reviewer identity remain unverified |
| E4 production-like deployment and UAT | PARTIAL / NOT_MEASURED | The local full Java/MySQL/Redis/Worker topology is built, started and functionally verified, including replica failover and dependency-outage behaviour; there is still no business UAT, no production-like environment, no operational sign-off and no TLS/credential or backup/restore validation |

Issues #104, #147 and #204 remain open. No production metric, real admissions
accuracy, cost saving or SLA is claimed anywhere in this record.

## 7. Repository state at handoff

- `docs/PROJECT_STATUS.md` remains the single maintained status ledger.
- The routing, keyword, judge-budget and harness-timeout changes are merged
  (PRs #222–#227). The draft-generation timeout knob and this record are on
  the branch of this document and must be reviewed before merge.
- The private validation directory holds the snapshot copy, the case set, the
  evaluation receipts, the diagnostic transcripts and the provider key. It is
  outside every Git repository and its contents are owner-only.
