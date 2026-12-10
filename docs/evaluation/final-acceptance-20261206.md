# Final acceptance ledger — 2026-12-06 (R01–R16)

Task code: `GAOBAO_FINAL_ACCEPTANCE_REMEDIATION_RELEASE`.
Baseline: master `8e91f74` (v3.2.2). Candidate branch: `governance/final-b-lite-java`
(PR #255). All model/research evidence below is **synthetic**; production remains
**HOLD**. This ledger is the current source of truth for this round; dated
reports remain historical snapshots.

## 0. Status

`RELEASED_AND_FROZEN_WITH_EXTERNAL_PRODUCTION_LIMITATIONS`.

- Engineering fixes are implemented and verified on synthetic data.
- PR #255 merged to `master` as `7f0c0a2908415cdedcfbed6264e81f6a899641f6`.
- Release `v3.3.0` and tag point to that commit; master CI (CI, CodeQL, Java
  Services) is green.
- Production (`PRODUCTION_VALIDATED`) is **not** claimed; production is HOLD.

## 1. R01–R16

| ID | Status | Evidence |
|---|---|---|
| R01 | `FIXED_AND_VERIFIED` | `benchmarks/b_lite_20261206/datasets/GOLD_REVIEW_ATTESTATION.json`; dataset bytes unchanged, sha256 `dce109f4…63de`, 32 case ids, reviewer Xander, owner-attested (not independent blind). |
| R02 | `FIXED_AND_VERIFIED` | Strict multi-dimension oracle in `benchmarks/b_lite_20261206/eval_chat.py`; 17 positive/negative probes in `test_scorer_probes.py` (all pass). Rejects off-topic policy answers, wrong school/score/province/subject, empty boundary replies, false year equality, hedge-only answers. |
| R03 | `FIXED_AND_VERIFIED` | Systemic `entity_major` false positive (generic “…专业” prose) fixed in `quality/judge/hallucination.py` + regression tests. Deterministic-first path for complete structured queries (`server/routes/chat.py`). Strict Chat run: 32/32 task success, 9 deterministic-path, 11 model first-pass, 1 fallback, 1/32 degraded (residual `POL-011` common-major name not verbatim in retrieved chunk). |
| R04 | `FIXED_AND_VERIFIED` | 12 formal synthetic research tasks through `/api/v1/chat` → `/chat/research-runs` → supervisor → Deep Agents → fixed SQL → Docker sandbox → host oracle: 10 `VERIFIED_RESEARCH`, 1 `VERIFIED_PARTIAL_RESEARCH`, 1 expected `no_admission_history`; 0 system/transport failures; 11 sandbox executions. Receipt: `artifacts/research_eval_20261206/research_eval_20261206T010547Z_reclassified.json`. |
| R05 | `FIXED_AND_VERIFIED` | Paired deterministic workflow vs Deep Agents over the same 12 scopes: contract satisfied 12/12 both; fact-hash match 11/11 where both produced facts; A = 0 calls / 0 tokens / 0 sandbox / 0.009s; B = 361,573 tokens / 11 sandbox / 32.25s (call count retired, see §3). `research_workflow_vs_deepagents_20261206T010559Z.json`. |
| R06 | `FIXED_AND_VERIFIED` | Chat receipt schema `b-lite-chat-eval/v2` (run_id, git sha/tree, dataset sha, oracle/judge version, model config hash, prompt version, DB hash); explicit `--eval`, strict pair-set equality, no mtime selection, B re-scored from full reply. |
| R07 | `FIXED_AND_VERIFIED` | Per-case route/path/degraded/flags/quality/`llm` (calls, tokens); full responses and events under ignored `artifacts/**/private/`; async usage settled after stream. |
| R08 | `FIXED_AND_VERIFIED` | `CatalogDataSourceConfig` no longer falls back to reader; explicit opt-in only; partial config fails fast; `deploy/java/provision-writer.sh` least-privilege writer; compose injects writer + admin tokens and no root app account. 77 JVM unit tests (69 catalog + 8 gateway) pass; the 16 `*IT` tests run in the new `java-mysql-integration` CI job. |
| R09 | `FIXED_AND_VERIFIED` | avg ordering, 0–1000 scale alignment, future-year rejection, NFKC normalization, pre-staging syntax validation, actor-scoped idempotency, publish preconditions, 4xx mapping, `rejected_by/at`; 16 real-MySQL IT pass (against MySQL 8.4 at Alembic head `20261206_0013`), now wired into the `java-mysql-integration` CI job. |
| R10 | `FIXED_AND_VERIFIED` | Gateway routes `/api/v1/admin/admissions/import-batches` to Java; Vue workbench adds a 招生写入 panel; CI java-compose smoke now runs Nginx→Gateway→Java→MySQL create/validate/approve/publish with invisible-until-publish. Java HTTP IT (16) + frontend typecheck/build (138 tests) pass. |
| R11 | `FIXED_AND_VERIFIED` | 0012 object-granular idempotent; 0013 strict unique-expression index verification; `scripts/admissions_duplicate_audit.py` read-only dry-run/plan. Isolated MySQL 8.4: fresh upgrade to head `20261206_0013`; 12 migration/duplicate tests pass. |
| R12 | `FIXED_AND_VERIFIED` | `setup_full_env.py` writes PBKDF2 hash (FP) and generated local service secrets (TP by rule). Hardened atomic 0600 / symlink-safe writes. Post-merge CodeQL on master re-scanned the changed flow and marked alert #33 `state=fixed`; open code-scanning alerts = 0. Assessment retained in `docs/security/codeql-33-assessment.md`. |
| R13 | `RESOLVED_BY_DESIGN_CHANGE` | Formal research chain (`research_supervisor`→`admissions_research_taskrun`→`admissions_deepagents`) imports no synthetic/readonly/decision-card assets; boundary test extended. Synthetic TaskRun plumbing remains a lab (shared data-shape only), documented in `formal-vs-labs.md`; no second formal engine. |
| R14 | `FIXED_AND_VERIFIED` | MySQL IT count 16; PR-open wording; gold attestation status; research default-on-when-configured; deterministic SQL vs ordinary LangGraph naming; current test/CI totals bound to SHA. |
| R15 | `FIXED_AND_VERIFIED` | Final metrics, boundaries and bad cases are documented in the engineering docs. |
| R16 | `FIXED_AND_VERIFIED` | PR #255 merged (`7f0c0a2`); tag/Release `v3.3.0` on that commit; master CI green; project frozen. |

## 2. Chat evaluation (synthetic, real MiniMax-M3.1-Flash)

Final run `artifacts/b_lite_20261206/chat_eval_20261205T232231Z-final.json`
(dataset sha `dce109f4…63de`, oracle `b-lite-chat-oracle-v2`, `git_sha`
`7b5c093`, tracked tree clean):

| Metric | Value |
|---|---|
| N | 32 |
| Strict task success (system delivery) | 32/32 |
| Deterministic path (0 model calls) | 9 |
| LLM first-pass success | 11/12 (of the LLM candidate path) |
| LLM fallback (caught model error) | 1 |
| Expected clarification/boundary | 7 clarify + 4 boundary = 11 |
| Degraded | 1/32 (3.1%) |
| Model calls | 60 |
| Tokens (budget snapshot) | 79,942 |
| Wall | 226.7s |

The first-pass denominator is the 12 tasks that entered a model path, **not
N=32**; the 9 deterministic SQL answers, 7 clarifications and 4 boundary cases
never produce a model draft and must not dilute the model metric. Recomputed
from the raw receipt by `benchmarks/b_lite_20261206/metrics_contract.py`
(`artifacts/b_lite_20261206/metrics_recomputed_232231Z.json`).

All deterministic dimensions pass 100%: eligible coverage, numeric grounding,
forbidden/ineligible schools, province/subject consistency, citation presence,
substantive policy answer, clarification slot request, boundary safety.

Pre-deterministic-first ablation (LLM-first) `chat_eval_20261205T225557Z-strict.json`:
32/32 final, 25/32 model-draft, 7 degraded, 81 calls, 128,528 tokens.

Structured comparison (explicit receipt, no mtime selection)
`workflow_vs_agent_v2_20261205T230413Z.json`: 12/12 pairs, A 12/12 @0.08s / 0
calls; B final 12/12, first-pass 7/12, 25 calls, 51,516 tokens, 12.85s.

## 3. Research evaluation (synthetic `EVAL_SYNTHETIC_ONLY`)

Model `openai:MiniMax-M3.1-Flash`; sandbox `sha256:c0f865c2…f91e26`; governor
backend Redis; dataset ref `eval-synthetic-research-20261206`; `git_sha`
`7b5c093`, tracked tree clean. Receipt
`research_eval_20261206T010547Z_reclassified.json` (raw
`research_eval_20261206T010527Z.json`).

| Metric | Value |
|---|---|
| Formal tasks | 12 |
| Complete success (`VERIFIED_RESEARCH`) | 10 |
| Reasonable partial (`VERIFIED_PARTIAL_RESEARCH`) | 1 |
| Reasonable refusal (`no_admission_history`) | 1 |
| System failures / transport / timeouts | 0 / 0 / 0 |
| Sandbox executed | 11 |
| Model calls | retired (see note) |
| Input tokens | 347,295 |
| Output tokens | 14,278 |
| Wall | 387.2s |

The run used the real product entrypoints; the host oracle verifies the sandbox
analysis (`analysis` groups + `analysis_sha256`). This is synthetic engineering
evidence, not real admissions accuracy or a provider invoice.

**Model-call count note.** The historical "77" (and earlier 90/172/82/249) came
from a request log reused across runs (90+82+77=249 cumulative lines) plus
post-hoc journal-window attribution; it is retired as a reproducible claim. The
harness now counts one `end`/`error` row per logical call in a fresh per-run log
and reports attributed vs unattributed calls. A fresh 1-task run validated this
at 7 calls, 7 attributed, 0 unattributed
(`artifacts/remediation_20261206/research_call_count_smoke_rs4.json`).

## 4. Workflow vs Deep Agents

Same 12 scopes, same snapshot, same oracle. Arm A = fixed SQL + host oracle
(no model, no container). Arm B = the formal Deep Agents receipts above.

| Metric | A | B |
|---|---|---|
| Complete / partial / refusal | 10 / 1 / 1 | 10 / 1 / — |
| Contract satisfied | 12/12 | 12/12 |
| Fact hash match | — | 11/11 |
| Model calls | 0 | many (historical 77 retired) |
| Tokens | 0 | 361,573 |
| Sandbox runs | 0 | 11 |
| Mean latency | 0.0098s | 32.25s |

Conclusion: for unambiguous structured cohorts the deterministic workflow
matches Deep Agents fact-for-fact at near-zero cost. Deep Agents adds planning,
dynamic adaptation and sandbox analysis; on this synthetic set it produced no
factual gain. Its scope should stay narrow: explicit multi-step/ambiguous
research, not structured fact retrieval.

## 5. Java / MySQL

- 77 JVM unit tests pass (69 catalog + 8 gateway, `mvn test`, JDK 21, no database).
- 16 real-MySQL integration tests pass (`AdmissionImportMySqlIT`, wired into the
  `java-mysql-integration` CI job with a MySQL 8.4 service + Alembic migration; HTTP-level: create/validate/approve/
  publish, idempotency, concurrent approve/publish, rollback, NULL-major upsert,
  invisibility-until-publish, audit, auth).
- Isolated MySQL 8.4: fresh Alembic upgrade to head `20261206_0013`; functional
  unique index `uq_admission_score_null_major`; 12 migration/duplicate tests
  pass (including duplicate-abort and post-remediation retry).
- Gateway compile + tests pass; frontend typecheck/build + 138 tests pass.

## 6. External constraints (not fabricated)

- Real admissions data authorization and redistribution rights.
- Provider contract/billing and real 429 quota.
- Production UAT, HA/SLO, multi-tenant acceptance.
- GitHub `security_events` scope to formally dismiss CodeQL #33 (or post-merge
  re-scan auto-close) by a repository administrator.

## 7. Evidence paths

- `benchmarks/b_lite_20261206/datasets/GOLD_REVIEW_ATTESTATION.json`
- `artifacts/b_lite_20261206/chat_eval_20261205T232231Z-final.json`
- `artifacts/b_lite_20261206/chat_eval_20261205T225557Z-strict.json`
- `artifacts/b_lite_20261206/workflow_vs_agent_v2_20261205T230413Z.json`
- `artifacts/research_eval_20261206/research_eval_20261206T010547Z_reclassified.json`
- `artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T010559Z.json`
- Private full responses/traces: `artifacts/**/private/` (gitignored).
- Research work dir: `<local-evidence-archive>/research-eval-20261206/`
  (private, not committed).

## 8. Errata (2026-12-09, documentation-only)

This dated receipt is preserved as written; the run and its raw receipts are not
changed. The following metric-boundary clarifications supersede earlier wording:

- **R03 / §2:** the 32/32 figure is **system delivery**, not model accuracy. The
  `11/12` figure is **non-degraded LLM-path delivery**, not strict first-pass;
  the legacy v2 receipt has no `rewrite_attempts`, so strict first-pass is
  **0/0/unobservable**. The delivery split is 9 deterministic SQL + 11
  non-degraded LLM-path delivered + 1 deterministic fallback + 7 clarify + 4
  refusal, 0 partial; clarify 7/7 and refusal 4/4 use `expected_behavior`
  denominators.
- **R04 / §3:** the one expected refusal is a task whose **terminal status is
  `FAILED` with `failure=no_admission_history`**. The business-outcome
  reclassification counts it as an expected refusal and reports `failed=0`; the
  underlying FAILED status must be disclosed. 0 transport; 11 sandbox.
- **R08 / R09 / §5:** the 77 unit / 16 IT figures belong to historical
  `v3.3.0`; the later `a3e261c` baseline was 80 unit / 18 IT. The current
  exact-SHA run is `a79095e`: Catalog 85 + Gateway 8 unit and 24 MySQL IT
  (MySQL 8.4.13), 0 failures/errors/skips. See
  `docs/evaluation/java-exact-sha-20261209.md`.
- **30-case holdout (reported elsewhere):** formal aggregate strict first-pass
  is 9/17 = 52.94%; 9/9 is only the successful-and-observable subset, not the
  aggregate rate.
