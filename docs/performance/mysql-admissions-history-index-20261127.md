# Admissions history index — measurement record (2026-11-27)

Scope: the bounded industrial admissions-history query filters by province,
year, subject type and major, then orders by `min_rank`. Migration
`20261127_0010` adds `ix_adm_history_scope_rank` on exactly those columns;
`db/models.py` is the single schema source and `db/schema_contract.py` ignores
this index only while adopting a pre-index legacy schema.

Evidence class: MySQL Community 8.4.13 with 110,000 synthetic admission-score
rows in a disposable schema. These are synthetic measurements from the
`fix/database-reliability-governance` workstream (PR #215), not real admissions
data, production traffic or an SLA.

| Query profile (30 samples) | Before | After |
|---|---:|---:|
| p50 | 15.267 ms | 4.838 ms |
| p95 | 17.630 ms | 8.272 ms |

The forward migration is additive and idempotent: it verifies any existing
index definition and preserves rows when upgrading from `20261125_0009`.
MySQL migration/integration tests live in `tests/test_mysql_migrations.py`
and require `MYSQL_TEST_URL` pointing at a disposable test schema.

Not measured here: production hardware, real data volumes, sustained
concurrency, or authorized admissions release. Those remain separate gates.
