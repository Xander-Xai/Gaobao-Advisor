# Admissions Import Governance (Java, B-Lite)

Phase 2 of the Gaobao final governance adds one write business closed loop
**inside the existing `java-services/catalog` service**. There is no new
microservice. The service keeps two business chains that must not be confused:

- **Read path** — `GET /api/v1/catalog/**` runs on the read-only `gaobao_reader`
  pool and issues `SELECT` only.
- **Write path** — `/api/v1/admin/admissions/import-batches/**` runs on the
  dedicated `gaobao_writer` pool: import → validation → review → transactional
  publish. Python keeps reading `admission_scores`; only a fully published
  batch changes that table, and staged rows are invisible until publish.

## Data model

`admission_scores` remains the published truth and the target of every publish
(unique key `uq_admission_score = (school_id, major_id, province, year, batch,
subject_type)`).

Four purpose-built tables are added by
`migrations/versions/20261206_0012_admission_import_governance.py`
(`down_revision = 20261205_0011`). A follow-up `20261206_0013` adds a functional unique index `uq_admission_score_null_major` on `admission_scores (school_id, province, year, batch, subject_type, (COALESCE(major_id,0)))` so school-level (NULL `major_id`) republish also dedupes:

| Table | Purpose |
| --- | --- |
| `admission_import_batches` | One import with `state`, `version`, counts, actors and timestamps. |
| `admission_import_records` | Staged rows (same business grain) + `validation_status` + `issues_json`. |
| `admission_import_requests` | Idempotency: unique `idempotency_key`, `request_hash`, `batch_id`. |
| `admission_publish_log` | One immutable row per successful publish (insert/update counts). |

`operation_audit_logs` is reused for actor-level audit; no parallel audit table
is introduced.

## State machine

```
DRAFT ──▶ VALIDATING ──▶ VALIDATED ──▶ APPROVED ──▶ PUBLISHED (terminal)
  │           │              │
  │           ▼              ▼
  │   VALIDATION_FAILED    REJECTED (terminal)
  │           │              ▲
  └───────────┴──────────────┘

Retry edges: DRAFT ──▶ VALIDATING, VALIDATION_FAILED ──▶ VALIDATING
Reject edges: DRAFT ──▶ REJECTED, VALIDATION_FAILED ──▶ REJECTED,
              VALIDATED ──▶ REJECTED
```

`DRAFT`, `VALIDATION_FAILED` and `VALIDATED` may be closed via `/reject`, so a
bad or abandoned batch does not stay open forever. `PUBLISHED` and `REJECTED`
remain terminal; no client payload can choose a target state.

* Transitions live in `AdmissionImportState` and are enforced server-side.
* Clients cannot set a state: the URL selects exactly one legal edge
  (`/validate`, `/approve`, `/reject`, `/publish`).
* Every mutating step is a conditional
  `UPDATE ... WHERE id = ? AND state = ? AND version = ?`, then `version + 1`.
  A loser of a race gets HTTP 409 and no side effects.

## Validation

`AdmissionValidationEngine` is pure (reference ids are supplied by the caller),
so it is unit-testable without a database. The score contract is strict:

* `min_score` is required and non-null; a missing value leaves the row invalid
  with `SCORE_REQUIRED`;
* `avg_score` / `max_score` are optional, but when present they must be non-null
  and pass the range/order checks (`0..1000`; `min <= avg`, `avg <= max` and
  `min <= max` when both operands are present);
* an explicitly `null` score field is rejected at payload parsing with
  `400 SCORE_EXPLICIT_NULL` (it is not treated as "absent");
* unknown import fields are rejected with `400 UNKNOWN_IMPORT_FIELD`; they are
  never silently dropped.

Per-row issues also include:

* required `school_id`, `province`, `year`, `batch`, `subject_type`;
* plausible `year` (2000–2100);
* `min_rank`, `plan_count >= 0`;
* duplicate business key inside the batch;
* school/major existence against `schools` / `majors`.

A batch becomes `VALIDATED` only when every staged row is `VALID`; otherwise it
becomes `VALIDATION_FAILED` with `issues_json` per row.

## Publish transaction

`AdmissionImportService.publish` is a single
`@Transactional(transactionManager = "writeTransactionManager")` unit:

1. load batch and require `APPROVED`;
2. claim it with the conditional state/version update;
3. re-run the validation contract on the staged rows (staging flags are not
   trusted once rows are approved) and refuse on any error;
4. upsert every `VALID` staged row into `admission_scores`
   (`INSERT ... ON DUPLICATE KEY UPDATE`, MySQL row-alias form); optional
   columns use `COALESCE(new.x, admission_scores.x)` so a missing value never
   overwrites a historical value with `NULL`;
5. insert `admission_publish_log` and `operation_audit_logs`;
6. commit.

Post-write rollback is proven, not inferred: the integration test
`publishFailureRollsBackEveryRowAndKeepsBatchApproved` installs a
`BEFORE INSERT` trigger on `admission_publish_log` that fails after both staged
rows have been upserted. `MockitoSpyBean` verifies the two upsert calls
happened; the batch remains `APPROVED` with its version unchanged; and no
publish log, audit or score row persists.

## Idempotency and concurrency

* `POST /import-batches` requires `Idempotency-Key`.
* The create transaction inserts `admission_import_requests` **first** (unique
  key), then the batch/records, then binds the key. A duplicate key race is
  re-read under `READ_COMMITTED`.
* Same key + same `request_hash` returns the original batch (no new side
  effects); same key + different hash returns `409 IDEMPOTENCY_CONFLICT`.
* Approve/publish use optimistic `(id, state, version)` updates, so concurrent
  requests produce exactly one winner and one 409 (covered by 2-thread tests).
* Publish retry after a lost response is read-only **only** when the caller
  reuses the original `X-Request-Id`: the service returns the committed
  `admission_publish_log` counts without re-upserting or writing another
  log/audit row. A missing or different request id still returns
  `409 PUBLISH_ALREADY_COMMITTED`, preserving the one-winner/one-409
  concurrency contract.

## Authentication

* Tokens come only from `CATALOG_ADMIN_TOKENS`, a JSON map
  `{"<token>":{"actor":"...","role":"operator|reviewer|publisher|admin|viewer"}}`.
* `AdminAuthFilter` resolves the bearer token (`Authorization: Bearer` or
  `X-Admin-Token`) before the controller; tokens are stored as SHA-256 digests
  and never logged.
* Missing/invalid token → `401 UNAUTHENTICATED`; authenticated but wrong role →
  `403 FORBIDDEN`.
* Role map: operator `create/validate`, reviewer `approve/reject`, publisher
  `publish`, admin all, viewer read-only. Any authenticated role may read.
* Role decisions use the same **normalized** path Spring MVC routes on:
  `UrlPathHelper` within-application path, percent-decoded, semicolon/matrix
  parameters stripped, and the action read from the last segment. So
  `publish;x` or `%70ublish` cannot fall through to the `operator` default. The
  HTTP IT covers operator `403` on publish plus publisher `200`.

## Endpoints

Base: `/api/v1/admin/admissions/import-batches`

| Method | Path | Role |
| --- | --- | --- |
| POST | `/` (`Idempotency-Key`) | operator |
| GET | `/` and `/{id}` | any authenticated |
| POST | `/{id}/validate` | operator |
| POST | `/{id}/approve` | reviewer |
| POST | `/{id}/reject` | reviewer |
| POST | `/{id}/publish` | publisher |

Staged rows live in the staging tables only, so
`GET /api/v1/catalog/admissions` cannot observe them before publish (verified
by test).

## Datasources

* `spring.datasource` stays the read-only reader pool
  (`hikari.read-only: true`).
* `CatalogDataSourceConfig` adds a `writeDataSource` from
  `CATALOG_WRITE_JDBC_URL` / `CATALOG_WRITE_USER` / `CATALOG_WRITE_PASSWORD`
  (optional `CATALOG_WRITE_POOL_SIZE`) plus a dedicated
  `writeJdbcTemplate` and `writeTransactionManager`; the writer is expected to
  be the least-privilege `gaobao_writer` account from
  `deploy/java/provision-writer.sh`.
* The write pool is **fail-closed**, not a reader fallback. Complete
  `CATALOG_WRITE_*` config wins. If any writer value is present but the config is
  incomplete, startup fails unless `CATALOG_WRITE_ALLOW_READER_FALLBACK=true` is
  explicitly set (an insecure opt-in for throwaway local tests). With no writer
  config at all, the pool is bound to an intentionally unusable URL so admin
  writes fail instead of silently running with reader privileges. The read
  catalogue repositories never use the write pool (`CatalogDataSourceConfig`,
  `CatalogWriteConfigTest`).

## Duplicate remediation for `admission_scores`

Migration `20261206_0013` fails closed when duplicate business keys already
exist. It never deletes or merges rows automatically: duplicates are a
data-quality decision for an operator. The pre-flight check groups by
`COALESCE(major_id, 0)`, so it covers **both** school-level (`major_id IS NULL`)
and non-NULL-major duplicate business keys.

### Read-only audit tool

`scripts/admissions_duplicate_audit.py` reports duplicate groups without
writing to the database. It only issues `SELECT` statements and works with
SQLite or MySQL through a SQLAlchemy URL.

```bash
# Human summary (default read-only)
python scripts/admissions_duplicate_audit.py --db-url "$DATABASE_URL"

# Machine-readable report, inspect at most 50 groups
python scripts/admissions_duplicate_audit.py --db-url "$DATABASE_URL" --json --limit 50

# Write a proposed survivor/merge plan for review only (no DB writes)
python scripts/admissions_duplicate_audit.py --db-url "$DATABASE_URL" --plan dup-plan.json
```

The report distinguishes:

* `identical` groups: every business/payload field matches; the plan proposes
  one survivor and lists the redundant candidate ids;
* `conflicting` groups: at least one field differs; the plan lists the
  conflicting fields and values and requires a manual merge decision.

`--dry-run` is accepted for clarity but the tool is always read-only. The
survivor choice is only a proposal; applying any merge is a manual database
change.

### Manual recovery flow

1. **Backup** the database (logical dump plus a restorable snapshot).
2. **Audit** with the tool above; keep the `--json` report and optional
   `--plan` file as review evidence.
3. **Manual merge** in a reviewed change set: choose the survivor, reconcile
   conflicting fields, then remove or re-key the redundant rows. Prefer
   explicit `UPDATE`/`DELETE ... WHERE id = ?` statements over bulk operations.
4. **Rerun the migration** (`alembic upgrade head` or the project entrypoint).
   `20261206_0013` re-checks the index definition and only then succeeds.

### Migration robustness and MySQL DDL limits

* `20261206_0012` is idempotent at object granularity: an existing table is
  kept, its expected columns are verified, and any missing index is created
  individually instead of skipping the whole table.
* `20261206_0013` verifies that the existing index is `UNIQUE` and covers
  `(school_id, province, year, batch, subject_type, COALESCE(major_id, 0))`.
  An index with the same name but a wrong definition is rejected with an
  explicit error.
* MySQL performs an **implicit commit** around DDL (`CREATE TABLE`,
  `CREATE INDEX`). A multi-statement Alembic upgrade therefore cannot be
  rolled back as one atomic transaction. On failure, fix the reported condition
  and re-run `upgrade`; the idempotent checks converge the schema. Always take
  a backup first. SQLite DDL transaction semantics differ, so passing on SQLite
  does not prove MySQL atomicity.

## Verification

* Unit: at the remediation SHA `a79095e` (tree `baf7d3e`), **Catalog 85 +
  Gateway 8** JVM tests, 0 failures/errors/skips, no database. The earlier
  reviewed baseline `a3e261c` was 80 (72 + 8); historical `v3.3.0` (`7f0c0a2`)
  was 77 (69 + 8) — both superseded.
* MySQL 8.4 integration: at `a79095e`, `AdmissionImportMySqlIT` **24** tests,
  0 failed/skipped, against MySQL **8.4.13** at `127.0.0.1:13306`, database
  `gaobao`, Alembic head `20261206_0013`. The earlier `a3e261c` baseline was 18;
  historical `v3.3.0` was 16. The CI job is `java-mysql-integration` and fails
  closed if the database is absent. Exact-SHA receipt:
  [`docs/evaluation/java-exact-sha-20261209.md`](../evaluation/java-exact-sha-20261209.md).
* Cross-language closure: `java-compose-smoke`
  (`scripts/verify_java_compose_ci.sh`) publishes through Nginx → Gateway →
  Catalog and then reads the same row through the Python `GET /api/v1/data/scores`
  API over the same MySQL, asserting identical score/rank fields.
* These are synthetic-seed and single-host Compose checks, not real-data,
  capacity or production-SLA acceptance.
