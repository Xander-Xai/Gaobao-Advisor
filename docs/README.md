# Documentation

This index is the stable navigation entry point for the repository documentation.
Three files have non-overlapping roles: the [main README](../README.md) is the
project introduction and navigation, [PROJECT_STATUS.md](PROJECT_STATUS.md) is the
single current status ledger, and [evaluation/INDEX.md](evaluation/INDEX.md) is the
single metric/evidence index that decides which receipt is current versus
historical. Dated audit records are immutable snapshots and must not be read as
live state.

## Start here

- [Main README](../README.md) — project overview, architecture, tested setup paths
  and capability boundaries.
- [Tutorial](../TUTORIAL.md) — command-line no-key demo and local development.
- [Code of Conduct](../CODE_OF_CONDUCT.md) — contributor covenant v2.1.
- [Scripts Index](../scripts/README.md) — lifecycle index for tracked scripts.
- [FAQ / troubleshooting](FAQ-TROUBLESHOOTING.md)
- [Project status](PROJECT_STATUS.md) — the single current status ledger for
  implementation, integration, verification and external acceptance.
- [Evaluation index](evaluation/INDEX.md) — the single metric/evidence index;
  current versus historical receipts, recomputation rules and evidence limits.

## Architecture and interfaces

- [Architecture](architecture/README.md) — routes, module ownership, data flow,
  deployment topology and source map.
- [Semantic request routing (Jev)](architecture/jev-routing.md) — default-on-when-keyed first-pass semantic routing, deterministic fallback, hard gates, failure matrix, observability and rollback runbook.
- [Product capabilities and architecture boundaries](architecture/product-capabilities-and-boundaries.md) —
  consultation, approved research, evidence, Context, Sandbox, and release boundaries.
- [Module responsibilities and engineering acceptance](architecture/module-responsibilities-and-acceptance.md) —
  module ownership, evidence classes, invariants, and external acceptance gates.
- [Industrial release contract](architecture/industrial-release-contract.md) —
  deployment candidate, configuration and release gates; not a production approval.
- [Approved admissions research TaskRun](admissions-research-taskrun.md) —
  default-on-when-configured chat requests, deterministic auto-authorization and
  audit, private journal, human approval, in-process supervisor and report boundary.
- [Chat research report](admissions-research-private-report-20261125.md) —
  session-owned request and report behavior.
- [API reference](../openapi.yaml) / [JSON schema](../openapi.json) — generated
  OpenAPI contract for the **Python FastAPI routes only** (`/api/v1/data/**`,
  `/api/v1/chat`, admin routes, etc.); a running service also exposes `/docs`.
  It does not describe the Java Catalog routes.
- [Java Catalog API](java-microservices.md#招生历史查询接口2026-12-02) — the
  `/api/v1/catalog/**` read-only contract, documented outside FastAPI OpenAPI.
- [Keyless full-stack reproduction evidence, 2026-12-02](validation/demo-closeout-20261202.md) —
  Vue → Gateway → Java Catalog → MySQL, Chat citation/refusal and scoped checks.
- [Database schema matrix](database-schema-matrix.md)
- [MySQL backup and restore](mysql-backup-restore.md) — streaming backup,
  integrity verification, explicit-target restore and CI smoke evidence.
- [Synthetic Agent regression gate](validation/agent-regression-gate-20261125.md)
  — fixed business-eval baseline, CI comparison, and evidence boundaries.
- [Admissions history index measurement](performance/mysql-admissions-history-index-20261127.md) — synthetic benchmark, not a production SLA.
- [ADRs](superpowers/adr/) — recorded architecture decisions.

## Guides and operations

- [Development and contribution](../CONTRIBUTING.md)
- [Java Gateway and Catalog](java-microservices.md)
- [Deployment candidate gates](deploy-checklist-updated.md)
- [Dependency policy and exceptions](dependency-exceptions.md)
- [Data license and provenance](../DATA_LICENSE.md)
- [Privacy statement and runtime boundaries](../PRIVACY.md)
- [Security policy](../SECURITY.md)
- [Third-party notices](../THIRD_PARTY_NOTICES.md)

## Validation and engineering evidence

- [Benchmark and evaluation entry point](../benchmarks/README.md)
- [Authorized research evaluation](validation/authorized-research-eval.md)
- [Real-model business evaluation, 2026-12-02](validation/real-model-eval-20261202.md)
- [MiniMax real-model research acceptance, 2026-12-01](validation/minimax-real-acceptance-20261201.md)
- [MiniMax research, Worker, Java and stability acceptance, 2026-12-03](validation/minimax-final-acceptance-20261203.md)
- [Research-default governance, 2026-12-04](validation/research-default-governance-20261204.md) — dated snapshot of the default-on capability contract, route classifier, authorization audit and supervisor; read current status and remaining gates from [PROJECT_STATUS.md](PROJECT_STATUS.md).
- [Harness and business acceptance snapshot, 2026-11-26](validation/harness-business-acceptance-20261126.md)
- [Context/provider budget evaluation](validation/context-ab-provider-budget.md)
- [Session snapshot validation](validation/session-compaction-snapshot-20261124.md)
- [Performance studies](performance/)
- [Security implementation notes](security/)
- [Historical audits](audits/) and [governance snapshots](governance/)
- [Reference-project governance review](governance/engineering-reference-review-2026-11-26.md)

The repository ships synthetic demonstration data only. Do not add real student
records, private conversations, credentials, or third-party content without
documented redistribution rights. A passing synthetic test is not evidence of
real model quality, real admissions accuracy, or production readiness.
