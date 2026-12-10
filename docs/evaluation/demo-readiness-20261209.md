# Demo readiness — exact-SHA status (2026-12-09)

Status matrix for the remediation round. These verdicts apply to the remediation
branch commit, not to a merged release or a production deployment.

- **Remediation commit:** `a79095eb1a471c85ffe106732700764831c4091f`
- **Tree:** `baf7d3ea03eb9a706de36013c5a4b82e02154c3d`
- **Base audit SHA:** `8e96df45f70896e397cf96f25a4f30169ec4fec0`
- **Branch:** remediation branch (pre-merge) (not merged to `master`)
- **Evidence archive:** `<private-evidence-archive>/evidence/`

This receipt records verification and documentation corrections. The
documentation corrections are committed after the code commit and do not modify
the code or tests under test. This does not change release tags or the
production verdict. Production is **HOLD**; the current demo/evaluation data
is synthetic; no production accuracy, independent blind test, or complete
IAM/multi-tenant claim is made.

## Verification at the exact SHA

| Suite | Result | Boundary |
|---|---|---|
| Java unit | Catalog **85** + Gateway **8**, 0 failures/errors/skips | `mvn -o -B -ntp -pl catalog,gateway -am test`, no DB; receipt [`java-exact-sha-20261209.md`](java-exact-sha-20261209.md) |
| Java MySQL IT | **24** passed, 0 failed/skipped | `AdmissionImportMySqlIT`, MySQL **8.4.13** at `127.0.0.1:13306`, db `gaobao`, head `20261206_0013` |
| Python | **2318 passed, 57 skipped, 3 xfailed**, 13 warnings, **483.75 s** | coverage TOTAL **16,411 statements / 3,811 missed / 76.78%** — not 100% |
| Frontend | **151 tests passed (24 files)** | `vue-tsc --noEmit` typecheck clean |

Archived raw logs: `python-coverage.log`, `java-unit-exact-sha.log`,
`java-it-exact-sha.log`, `frontend-full.log`, `frontend-typecheck.log` under the
evidence archive path above.

### Scenario A cross-language closure

- **Verified:** the Java MySQL IT publishes a synthetic row through the real
  import/validate/approve/publish transaction; the Python catalog service
  `server/services/data_catalog.search_scores` then reads that row from the same
  MySQL (`集成测试大学`, 示例省, 2025, 650/660/670/rank 1000) without a Java reader.
  Evidence: `java-publish-for-python-read.log`,
  `python-reads-java-published.log`.
- **Environment-limited:** the full Nginx/Java/Python Compose image build was
  attempted in this environment but stopped during the Docker build because the
  in-container Maven download of `jna-platform`/`jna` was interrupted
  (`Premature end of Content-Length delimited message body`). This is a network
  limitation, not a test or code failure. Re-run `verify_java_compose_ci.sh` on a
  network-enabled CI runner to obtain the full Compose receipt.

### Python skip distribution (57)

- **MySQL 20:** `admin_mysql` 8 + `mysql_migrations` 8 +
  `mysql_null_major_unique` 4 (all `MYSQL_TEST_URL` unset).
- **Redis 30:** `admin_limits_redis` 12 + `queue_recovery` 6 +
  `redis_worker` 4 + `llm_governor_redis` 3 + `worker_integration` 5.
- **SDK 5:** `admissions_deepagents` 2 + 3 collection-level module skips.
- **Other 2:** `agent_core` 1 (permanent removed-helper skip) +
  `research_reliability` 1 (missing `langchain_openai`).

### Coverage boundaries

3 strict xfails: `tests/test_research_acceptance_matrix.py` scenarios 9, 10, 15.
0%-coverage modules in this run:

| Module | Statements |
|---|---:|
| `server/agent/deepagents_adapter.py` | 215 |
| `server/agent/deepagents_checkpoint.py` | 78 |
| `server/agent/deepagents_tool_ledger.py` | 122 |
| `server/agent/governed_chat_model.py` | 59 |
| `server/agent/native_taskrun_harness.py` | 39 |
| `server/agent/portfolio_sql_oracle.py` | 82 |
| `server/services/vector_index.py` | 117 |

`null_major` 4 tests were not run because `MYSQL_TEST_URL` was unset; the
research retry test was skipped because `langchain_openai` is absent.

## T-01..T-11 status matrix

| Task | Area | Verdict | Evidence |
|---|---|---|---|
| T-01 | Policy evidence gate / terminal refusal | PASS | SQL rows no longer exempt a policy question from RAG evidence; an explicit refusal is terminal. `tests/test_t01_policy_evidence_gate.py`, `tests/test_chat_routing_contract.py` |
| T-02 | Multi-session message/slot isolation | PASS | Per-session message/slot buckets and session-keyed views. `frontend/src/stores/__tests__/sessionIsolation.test.js` (part of the 151 passing frontend tests) |
| T-03 | Path-normalized role enforcement | PASS | Decoded, matrix-stripped, segment-aware path; HTTP IT asserts operator publish 403 and publisher 200. `AdmissionImportMySqlIT`, `AdminAuthFilterTest` |
| T-04 | Score contract / strict import fields | PASS | `min_score` required; explicit null → `SCORE_EXPLICIT_NULL`; missing → `SCORE_REQUIRED`; unknown fields → `UNKNOWN_IMPORT_FIELD`; `COALESCE` preserves historical optional values. `ImportPayloadStrictnessTest`, `AdmissionValidationEngineTest`, `AdmissionImportMySqlIT` |
| T-05 | Sandbox non-zero-exit stderr handling | PASS | Untrusted stderr text is not printed; the diagnostic records rc, length and a short SHA-256 only. `benchmarks/sandbox_workspace.py`, `tests/test_sandbox_workspace.py` |
| T-06 | Stable import/publish idempotency keys | PASS | Create keeps a stable `Idempotency-Key`; publish sends a per-batch `X-Request-Id`, and same-id retry replays read-only. `frontend/src/api/admin.ts`, `AdminImportPanel.spec.ts`, `AdmissionImportMySqlIT` |
| T-07 | Post-write rollback proof | PASS | `BEFORE INSERT` trigger on `admission_publish_log` fails after both upserts; `MockitoSpyBean` verifies two upsert calls; batch remains `APPROVED`/version unchanged; no log/audit/score rows persist. `publishFailureRollsBackEveryRowAndKeepsBatchApproved` |
| T-08 | Metric wording corrections | PASS | Docs now distinguish system delivery, non-degraded LLM-path delivery, strict first-pass, fallback/refusal/partial, and disclose research terminal FAILED statuses. `README.md`, `docs/evaluation/INDEX.md`, `docs/PROJECT_STATUS.md`, dated-receipt errata, and this receipt |
| T-09 | README Oracle path / data wording | PASS | Formal host Oracle now points to `server/agent/admissions_analysis_sandbox.py` (host `_expected()`); `portfolio_sql_oracle.py` is labeled the synthetic-only lab TaskRun oracle. Data wording distinguishes current synthetic demo data from historical third-party-derived assets with unverified redistribution rights. |
| T-10 | External repository sync | PENDING OWNER | Out of scope for this repository; no edits made. |
| T-11 | Test-boundary disclosure | PASS | This receipt discloses 57 skips, 3 xfails, 0%-coverage modules, and the exact-SHA Java run. |

## Remaining demo risks (disclosed, not hidden)

- The frontend publish `X-Request-Id` is kept **in memory only**; a page reload
  loses it, so retrying an already-committed publish with a new id can return
  `409 PUBLISH_ALREADY_COMMITTED` instead of a read-only replay.
- T-10 remains a separate authorization/owner action; the private
  external repository was not touched.
- Production is **HOLD**. The demo is synthetic and must not be presented as
  real admissions accuracy, an independent blind test, or complete
  IAM/multi-tenant work.
- The sandbox demo is optionally enabled; the standard demo still does not
  execute real research without the required data/model/image/approval
  configuration.
