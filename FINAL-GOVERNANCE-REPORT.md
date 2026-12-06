# FINAL GOVERNANCE REPORT — B-Lite + Java

> **HISTORICAL PRE-MERGE SNAPSHOT (superseded).** This report was written
> before the v3.3.0 merge/tag. Its "do not tag before human merge" status and
> its Java/test counts (48/85) are pre-merge and **not current**. The current
> authoritative ledgers are [`docs/evaluation/final-acceptance-20261206.md`](docs/evaluation/final-acceptance-20261206.md),
> [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) and
> [`docs/evaluation/INDEX.md`](docs/evaluation/INDEX.md). Numbers in this file
> are preserved as history and must not be cited as current.


Task code: `GAOBAO_FINAL_GOVERNANCE_B_LITE_JAVA`
Date: 2026-12-06 (WSL2 / opencode)

## A. Final status

**`RELEASED_AND_FROZEN_WITH_EXTERNAL_PRODUCTION_LIMITATIONS`**

This supersedes the earlier `READY_FOR_HUMAN_ACCEPTANCE_WITH_EXTERNAL_BLOCKERS`
label. The current authoritative ledger is
[`docs/evaluation/final-acceptance-20261206.md`](docs/evaluation/final-acceptance-20261206.md).
Internal engineering work is implemented and verified on synthetic data;
production acceptance remains **HOLD** (external authorization / real data /
provider contract / UAT-HA-SLO). The v3.3.0 tag/Release is created only after
the exact PR head passed CI and was merged as `7f0c0a2`; tag/Release `v3.3.0`
point to that commit.

## B. Version and delivery

| Item | Value |
|---|---|
| Audited master / release | `8e91f74` = v3.2.2 |
| Candidate branch | `governance/final-b-lite-java` |
| Candidate | branch `governance/final-b-lite-java`, PR #255 (HEAD; substantive code commit `dbd43a8`, based on `8e91f74`) |
| Eval code provenance | candidate worktree; dataset sha256 `dce109f4…63de` |
| Release | none proposed beyond candidate; do not tag before human merge |
| PR | #255 open from `governance/final-b-lite-java`; exact-head CI then merge |
| CI | candidate commit must pass existing required checks before merge |

## C. Audit findings F-001 … F-025 — disposition

| ID | Disposition | Note |
|---|---|---|
| F-001 | CONFIRMED / baseline | master v3.2.2 `8e91f74` verified; no change |
| F-002 | CONFIRMED | main clone dirty/old; work done in clean `final-b-lite-20261206` |
| F-003 | ACCEPTED_LIMITATION | 本机 pre-rewrite / 隔离区 / 私有验证目录未提交、未上传（路径与内容不外传） |
| F-004 | FIXED (hardened) / FP documented | CodeQL #33: atomic 0600 write; salted PBKDF2 hash; `docs/security/codeql-33-assessment.md`; alert not auto-dismissed (no `security_events` scope) |
| F-005 | FIXED | formal `CLARIFY` now fires; README corrected; "labels not 7 workflows" retained |
| F-006 | EXTERNAL_BLOCKER | synthetic-only, production HOLD; issues #104/#147/#204/#216/#219/#220 stay open |
| F-007 | FIXED (new write domain) | Java import/QAreview/publish; no longer read-only only |
| F-008 | FIXED (scorer) / documented | F08 off-topic no longer full success; degradation analysis written |
| F-009 | FIXED (reliability) / ACCEPTED_LIMITATION | bounded retry/timeout/lease fixes; historical sub-types undeterminable |
| F-010 | SUPERSEDED by new eval | replaced by N=32 real-model candidate eval |
| F-011 | ACCEPTED_LIMITATION | RAG retrieval gold owned by Beauty; no new gold built |
| F-012 | SUPERSEDED / default-off retained | no new Context/Memory/Skills tuning |
| F-013 | VERIFIED_EXISTING | demo stack healthy; eval used isolated seed |
| F-014 | ACCEPTED_LIMITATION | latency is small-sample descriptive, not SLA |
| F-015 | FIXED (new bad cases) | cases 6–10 added; 1–5 retained |
| F-016 | VERIFIED_EXISTING | local assets reconciled; no re-merge |
| F-017 | PARTIAL / doc consolidation | new focused docs added; full 117-file move intentionally not done |
| F-018 | VERIFIED_EXISTING | three-project complementarity unchanged |
| F-019 | ACCEPTED | Java still not a core JD differentiator; write domain is a bonus |
| F-020 | NEEDS_USER_CONFIRMATION | attribution/employment not asserted |
| F-021 | VERIFIED_EXISTING | external phase7-work not interfered with |
| F-022 | ACCEPTED_LIMITATION | full suite not run; targeted suites run per change |
| F-023 | FIXED (extended) | third loop now Java write + publish -> Python read |
| F-024 | VERIFIED_EXISTING | fail-closed preserved; not weakened |
| F-025 | SUPERSEDED | approved Option B-Lite + Java supersedes minimal-A recommendation |

## D. Core business fixes

- **CLARIFY (F-005)**: `classify_request` receives real profile completeness
  after the graph; a follow-up turn is labelled `CLARIFY`; gaokao uses
  `province/score_rank/subject`; policy questions are not forced to clarify.
  Tests: `tests/test_chat_clarify_contract.py` (4).
- **Evidence Gate over-kill (F-008)**: DB-bound numbers, SQL entities and user
  slots are now evidence; invented numbers/schools and prose fragments still
  fail. Tests: `test_source_attribution_evidence.py`,
  `test_hallucination_entity_precision.py`.
- **F08 off-topic**: deterministic `benchmarks/eval_relevance_gate.py` wired into
  the harness; off-topic can no longer pass as full success. Degradation
  analysis: `docs/evaluation/evidence-gate-degradation-analysis-20261206.md`
  (30/39: 18 numeric/attribution, 9 judge hard-flag, 2 fallback, 1 retrieval;
  23 completed, 4 not, 3 partial).
- **Research transport failures (F-009)**: bounded retry incl. connection/
  timeout/504, wall-clock cap, Deep Agents provider path retries through the
  governor, interrupted TaskRuns finish FAILED (lease released). All 5
  historical failures classified as provider transport before a verified
  result; per-attempt sub-types undeterminable. Tests:
  `tests/test_research_reliability_20261206.py` (13).
- **Routing**: REFUSE only for policy/knowledge without RAG; knowledge
  phrasings route to corpus. Tests in `tests/test_chat_routing_contract.py`.

## E. Java business closed loop

`java-services/catalog` (same service, no new microservice), package
`com.xsuperplay.gaobao.catalog`:

- State machine `DRAFT→VALIDATING→VALIDATED→APPROVED→PUBLISHED` (+
  `VALIDATION_FAILED`, `REJECTED`), server-enforced transitions.
- `admission_scores` remains the single published truth read by Java Catalog and
  Python; staging tables are separate (`admission_import_batches`,
  `admission_import_records`, `admission_import_requests`,
  `admission_publish_log`); audit reuses `operation_audit_logs`.
- One `@Transactional` publish: conditional `(id,state,version)` claim →
  `INSERT … ON DUPLICATE KEY UPDATE` → publish log + audit → state; forced
  failure rolls back with no partial rows.
- Idempotency `idempotency_key` + `request_hash`: replay returns original; same
  key/different content → 409. Optimistic concurrency: concurrent approve/
  publish → one winner, no double publish.
- Auth: `CATALOG_ADMIN_TOKENS` JSON, token→actor/role server-side; operator/
  reviewer/publisher/admin/viewer; 401/403; tokens not logged. Separate write
  datasource; reader stays read-only.
- **Verified**: 48 Java unit tests; 16 real-MySQL 8.4 integration tests
  (`AdmissionImportMySqlIT`, incl. school-level NULL-major republish); migration head `20261206_0013`.
- Doc: `docs/business/admissions-import-governance.md`.

## F. Architecture before/after

- `server/routes/chat.py` now delegates deterministic fact gates to
  `server/routes/answer_gate.py` (re-exported for callers); route module owns
  request/SSE orchestration.
- `tests/test_formal_labs_boundary.py` enforces: public routes never import
  synthetic/readonly/decision-card labs; experiment API is namespaced
  `/api/v1/admin/agent-experiments`, operator + feature gated; formal research
  entrypoints are `research_supervisor → admissions_research_taskrun →
  admissions_deepagents`. Doc: `docs/architecture/formal-vs-labs.md`.
- Known documented coupling: formal TaskRun plumbing imports synthetic demo
  data-shape models; recorded, not rewritten (avoid destabilising verified
  research harness).

## G. Real-model evaluation

`MiniMax-M3.1-Flash`, N=32 (6 SQL / 12 policy / 4 clarify / 4 boundary / 6
multi-turn), synthetic `SYNTHETIC_DEMO`, deterministic oracle, candidate gold.

| Metric | Value |
|---|---:|
| Delivered task success | 32/32 = 100% |
| First-pass success (not degraded) | 16/32 = 50% |
| Degraded / degraded-but-completed | 16 / 16 |
| Errors | 0 |
| Review codes | JUDGE_REJECTED 15, JUDGE_UNAVAILABLE 2, none 15 |

Caveats: candidate-generated gold, synthetic, single run, no human blind
review, N=32 not 40. Not model accuracy / not production. Receipt:
`artifacts/b_lite_20261206/chat_eval_20261205T193522Z.json`; write-up
`docs/evaluation/b-lite-real-model-eval-20261206.md`.

## H. Fair comparison (structured subset)

Same 12 SQL/personalized tasks, same oracle: deterministic no-model workflow vs
real-model graph.

| | A deterministic | B real model |
|---|---:|---:|
| Final success | 12/12 | 12/12 (via fallback) |
| First-pass | 12/12 | 4/12 |
| Mean latency | 0.11 s | 24.56 s |
| Model calls/task | 0 | ≥1 |
| Quadrants | A-ok/B-ok 12 | others 0 |

Conclusion: structured facts are better served by deterministic SQL; dynamic
model/harness is not justified for this class. The sandboxed Deep Agents
research harness was **not** exercised (needs approved dataset + sandbox image +
provider quota) — documented limitation, not hidden. Receipt:
`artifacts/b_lite_20261206/workflow_vs_agent_20261205T193911Z.json`.

## I. Interview metrics classification

- **Resume-worthy (with boundary)**: Java import→QA→review→atomic publish with
  idempotency/concurrency/audit + real MySQL (16 IT / 85 unit); deterministic
  workflow vs model on structured tasks (12/12 @0.11s/0 calls vs 12/12 final,
  4/12 first-pass @24.6s); real-model Chat 32/32 delivered / 50% first-pass
  (synthetic, candidate gold).
- **Interview supplement**: F08 relevance gate; degradation analysis 30/39;
  research reliability retry/lease fixes.
- **Engineering docs only**: full 32-case table, per-scenario breakdown.
- **Do not use**: "100% model accuracy", "human-blind benchmark", "production
  validated", "Harness proved superior", "Hybrid RAG", any real-data claim.

## J. Bad cases

Cases 1–5 retained (from earlier rounds); cases 6–10 added this round:
evidence-blind attribution, judge prose-entity false positives, RAG-only judge
evidence, REFUSE-on-fact-query, narrow knowledge routing. Full detail in
`docs/bad-cases.md`. Each separates real defect / historical / this-round /
limitation.

## K. Repository governance

- Branch `governance/final-b-lite-java` from `8e91f74`; one main PR planned.
- Issues #104/#147/#204/#216/#219/#220 stay **OPEN** (external authorization /
  production acceptance). Internal progress recorded in docs, not by closing.
- CodeQL #33: hardened + FP rationale; not auto-dismissed (token scope).
- Local assets: `bplus-20261205`, `eval-final-20261203`, `gaobao-final-delivery`,
  `minimax-enhancement-20261203`, `redis-governor-20261205` already reconciled/
  archived in prior rounds; not re-merged. Pre-rewrite/隔离区/私有验证目录（含潜在真实数据）未改动、未上传；具体路径见受控本地记录。
- No release/tag proposed before human merge.

## L. Resources and test efficiency

- Targeted suites per change (chat routing, gates, judge, research reliability,
  migrations, Java). No full 200-file pytest run.
- Real model: 32 chat turns (3 runs incl. pilots/final) + 0 research harness
  runs. Credentials read from container env at runtime; never written/logged.
- Redis on 6379 is filtered in this host; used test Redis `127.0.0.1:16379`.
  This is an environment fact, not a product change.
- Not repeated: historical 39/39, 13/13, 19/24, Context/Skills/Memory A/B (kept
  as historical, not merged with new numbers).
- Java: 48 unit + 16 MySQL IT (subagent-run and re-verified unit build here).

## M. Deliverable paths

- `FINAL-GOVERNANCE-REPORT.md` (this file)
- `INTERVIEW-EVIDENCE-PACK.md`
- `docs/evaluation/b-lite-real-model-eval-20261206.md`
- `docs/evaluation/evidence-gate-degradation-analysis-20261206.md`
- `docs/validation/research-transport-failure-analysis-20261206.md`
- `docs/business/admissions-import-governance.md`
- `docs/security/codeql-33-assessment.md`
- `docs/architecture/formal-vs-labs.md`
- `docs/bad-cases.md` (cases 1–10)
- `artifacts/b_lite_20261206/` (chat eval + comparison receipts)
- `benchmarks/b_lite_20261206/` (harness, datasets, comparison)
- Source: `server/routes/answer_gate.py`, `server/routes/chat.py`,
  `server/graph/nodes/{route,source_attribution,judge_node,intent}.py`,
  `server/agent/{research_routing,llm_reliability,governed_chat_model,
  admissions_research_taskrun}.py`, `quality/judge/hallucination.py`,
  `java-services/catalog/**`, `migrations/versions/20261206_0012_*.py`, `20261206_0013_*.py`.

## N. Human acceptance required

1. Review + merge the PR (do not auto-merge).
2. Decide release/tag after merge (not done here).
3. Independent human Gold review (current gold is candidate-generated).
4. Project attribution/employment wording (`NEEDS_USER_CONFIRMATION`).
5. Disposition of sensitive local assets (never auto-deleted/uploaded).
6. Authorization for syncing materials to the career repo.
7. Optional: run the sandboxed Deep Agents research comparison with approved
   dataset/sandbox/quota.
