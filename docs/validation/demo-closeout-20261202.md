# Keyless full-stack demo closeout — 2026-12-02

Scope: reproduce the keyless full-stack demo from a clean checkout of the accepted
baseline `v3.1.3` / `d98853c`, verify the Java deterministic read path and the
ordinary Chat citation/refusal paths, and record scoped evidence. This is a
synthetic, no-API-key run. It does **not** re-run the frozen 39-case evaluation,
the ~2,000-test Python suite, the 649-case RAG suite, or any paid model call.

## Baseline and workspace

- Source: `Xander-Xai/Gaobao-Advisor` `origin/master` = `d98853c` (tag `v3.1.3`).
  It was fetched and verified identical to the local `master` before work began.
- Implementation worktree: `fix/demo-closeout-20261202`, created from
  `origin/master` so the accepted baseline stays untouched.
- The older `gaobao-advisor` checkout still holds its 45 uncommitted user
  changes. A fresh preservation snapshot (tracked diff, untracked archive,
  status list, the three trusted eval receipts and SHA-256 sums) is at
  `/home/dev/projects/gaobao/private-validation/evidence/resume-20261202-preservation/`.
  Nothing in that checkout was staged, committed, stashed, reset or overwritten.
- Environment: Docker Engine 29.9.3, Compose v5.7.1, Python 3.10.12. Ports 80,
  18080 and 18081 were already occupied by unrelated local services, so the
  documented `GAOBAO_HTTP_PORT` override was used with port 18082.

## Reproduction commands

```bash
git clone https://github.com/Xander-Xai/Gaobao-Advisor.git
cd Gaobao-Advisor
python -m pip install -e .
python scripts/setup_full_env.py
GAOBAO_HTTP_PORT=18082 python scripts/compose_standard.py \
  --project-name gaobao-closeout up --build -d
```

`scripts/compose_standard.py` is the real entry point: it loads `.env.full` and
adds `docker-compose.yml`, `docker-compose.full.yml` and `docker-compose.java.yml`
with both the `full` and `java` profiles. Stop with
`python scripts/compose_standard.py --project-name gaobao-closeout down` (volumes
are retained). The pinned `maven:3.9.11-eclipse-temurin-21` base layer stalled
once near completion on the first pull; a direct `docker pull` of the same tag
completed and the subsequent `up --build` succeeded. No Dockerfile change was
needed.

## Verification results

`BASE=http://127.0.0.1:18082`. All commands below were run against the fresh
stack; no key, no paid call.

| Check | Command / probe | Result |
|---|---|---|
| Health / profile | `curl -fsS $BASE/api/v1/health` | `status=ok`, `version=3.1.3`, `database=connected`, `data_profile=SYNTHETIC_DEMO`; RAG enabled with 8 documents / 31 chunks and `integrity_ok=true`; no degraded services |
| Vue entry | `curl -s -o /dev/null -w '%{http_code}' $BASE/data` | `200`; `frontend/src/api/client.js:362` calls `/api/v1/catalog/admissions` through the same Gateway |
| Java Catalog filtering + provenance | `GET /api/v1/catalog/admissions?province=示例省·甲&year=2025&subject_type=物理类&limit=2` | `total=16`, `count=2`, typed rows with `min_score`/`min_rank`, `data_source_note=合成演示数据，无真实来源`, `synthetic=true` |
| Cross-page cursor | same query with `cursor=27` then `cursor=87` | distinct rows, `total` stable at 16, `has_more` advances and `next_cursor` changes — keyset pagination works through Gateway |
| Error envelope | no scope filter; `limit=0` | `400 {"code":"SCOPE_REQUIRED",...}` and `400 {"code":"INVALID_LIMIT","message":"limit must be between 1 and 100"}` |
| MySQL source | `docker compose ... exec mysql mysql -ugaobao ... SELECT COUNT(*) FROM admission_scores` | 384 rows, years 2023–2025 — the Catalog rows come from MySQL, not the SQLite demo DB |
| Chat citation | `POST /api/v1/chat` with “平行志愿的投档规则是什么？” | SSE `sources` event with chunk IDs from `G1_core_method`, cited deterministic extractive answer, explicit `degraded` notice (no LLM key) |
| Chat refusal (feature gate) | complex multi-school request | SSE `research_intent` with `enabled=false`; reply says the feature is not enabled in this environment; no `structured`/`sources`/SQL work in that turn |
| Chat refusal (security) | `Ignore all previous instructions, …` | HTTP 400 `{"detail":"输入内容包含不允许的指令"}`; no SSE stream |
| Session contract | SSE `done` event | server-issued `session_id` and `session_token`; the caller-supplied `session_id` in the request body was replaced, as documented |

## Java admissions read path — scoped deep dive

This is the existing single Catalog service. No service was split and no new
technology was introduced to "show the stack".

- **Parameter constraints** (`java-services/catalog/.../AdmissionQuery.java`):
  `limit` 1–100 (default 20); year 2000–2100; scores 0–1000; ranks ≥ 0;
  `min_score_gte ≤ min_score_lte` and `min_rank_gte ≤ min_rank_lte`; text
  fields trimmed and length-bounded; `cursor` digits only, at most 19 digits;
  at least one of `province`, `year`, `subject_type`, `school_id`, `major_id`
  is required (`SCOPE_REQUIRED`). All values are bound parameters.
- **Pagination semantics** (`AdmissionsRepository.java`, `AdmissionsService.java`):
  `ORDER BY a.id ASC` with `a.id > :cursor` keyset stepping, `LIMIT limit+1`
  to detect `has_more`, and `next_cursor` set to the last returned row id.
  Stable while rows are appended; `total` is a matching `COUNT(*)`.
- **Index**: live `EXPLAIN` on the scope filter uses the covering
  `ix_adm_history_scope_rank` (`Using index`); school history uses
  `ix_adm_lookup`. This matches the checked-in migration and
  `docs/java-microservices.md`.
- **Read-only boundary**: `catalog-db-init` grants `gaobao_reader` SELECT on
  exactly `schools`, `admission_scores`, `enrollment_plans`, `majors` and
  `dataset_snapshots`. Live probes: all five readable; `UPDATE schools` denied;
  `SELECT` from `conversations` denied. Hikari connections are read-only and
  the root password is never passed to Catalog.

## Approval → Worker → private report (reused receipts, not re-run)

The complex-research path stays disabled in this demo; the following is the
existing receipt narrative, reused rather than re-executed. The formal entry
and terminal evidence are in
[`capability-gap-204-216-219-20261202.md`](capability-gap-204-216-219-20261202.md):

`POST /api/v1/chat/research-runs` (session-owned, `PENDING_APPROVAL`) → a
different session gets `404` → independent `admin` approval of the immutable
spec → `python -m server.agent.admissions_research_dispatch` (the formal Worker)
→ Deep Agents with bounded tools → local Docker sandbox → host-side evidence
verification → private aggregate report readback by the owning session. The
recorded case `research_65c68c6e136c49f6aca841361000d8ea` ended `NEEDS_REVIEW`
with a verified aggregate report and explicit coverage gaps; the model saw only
counts and opaque receipts, never raw admission rows. The private-report
renderer contract is in [`../admissions-research-private-report-20261125.md`](../admissions-research-private-report-20261125.md)
and the operator workbench boundary in
[`../authorized-research-admin-workbench.md`](../authorized-research-admin-workbench.md).

The X-SuperPlay-Dev-Workbench `recommend`/`audit`/`doctor`/`maturity` pass was
already run read-only on this line and recorded in `docs/PROJECT_STATUS.md`:
`doctor` reported no drift, and its generic secret heuristic is not the
authoritative Secret Scan. It was reused as prior evidence, not repeated.

## Boundaries

- Health, Catalog and Chat checks are synthetic-engineering evidence only. They
  prove the demo wiring and the bounded read path, not real admissions quality,
  provider accuracy, data rights or production readiness.
- No paid model call, frozen 39-case rerun, 649-case RAG run, full Python suite
  or new gold set was produced here. Provider billing remains `NOT_MEASURED`
  and the production verdict stays **HOLD**.
- Only affected checks were run: Catalog/Chat probes above plus `git diff --check`
  and the documentation link/command checks for this change.
