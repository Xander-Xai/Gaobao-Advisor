# `scripts/` Index

Lifecycle index for the 50 tracked files under `scripts/`. No scripts were
bulk-deleted; historical 2025 one-off import/fix scripts are retained for
reproducibility and reference.

Classification was verified with `git grep` against `.github/`, `Makefile`,
`docs/`, `server/`, `tests/`, and `scripts/`. Entries marked "self-documented"
have no references outside their own file.

Category counts: **Active: 18**, **Verification & benchmark: 11**,
**Historical one-off: 21** (total 50).

## Active CI / Release / Security / Ops

| File | Lifecycle | Purpose | Evidence (`git grep`) |
| --- | --- | --- | --- |
| [`__init__.py`](__init__.py) | Active | Package marker enabling `python -m scripts.*` and `from scripts import ...`. | `.github/workflows/ci.yml:58`; `tests/test_mysql_backup_tool.py:12` |
| [`admin_smoke.py`](admin_smoke.py) | Active | One-command admin smoke test against a temporary synthetic SQLite database. | `.github/workflows/ci.yml:182`; `Makefile:53` |
| [`check_sensitive_files.py`](check_sensitive_files.py) | Active | CI guard for tracked/staged sensitive paths and large files. | `.github/workflows/ci.yml:328`; `tests/test_sensitive_file_guard.py:11,54`; `docs/audits/gaobao-issue-58-remediation.md:439` |
| [`compose_standard.py`](compose_standard.py) | Active | Canonical local synthetic Docker Compose deployment entry point. | `docs/FAQ-TROUBLESHOOTING.md:5,32,52`; `docs/architecture/README.md:80,111`; `docs/java-microservices.md:46` |
| [`crontab.example`](crontab.example) | Active | Cron template for memory pruning (and the legacy auto-update entry). | `docs/governance/remaining-engineering-risks.md:224`; `scripts/crontab.example:3,7` |
| [`deploy_monitoring.sh`](deploy_monitoring.sh) | Active | Deploys the additive Prometheus/Grafana/Loki/Alertmanager monitoring stack. | `docs/architecture/module-responsibilities-and-acceptance.md:92`; `docs/deploy-checklist-updated.md:141`; `tests/test_monitoring_stack_contract.py:159` |
| [`export_openapi.py`](export_openapi.py) | Active | Exports the FastAPI OpenAPI contract to the committed artifacts. | `tests/test_openapi_contract_sync.py:17,22` |
| [`hash_admin_password.py`](hash_admin_password.py) | Active | Generates PBKDF2 admin password hashes required by admin auth. | `server/admin/auth.py:153,182` |
| [`mysql_backup.py`](mysql_backup.py) | Active | Verified, compressed MySQL backup/restore operator CLI. | `.github/workflows/ci.yml:253,255`; `docs/mysql-backup-restore.md:3,8,17,32,51,72`; `tests/test_mysql_backup_tool.py:12,17` |
| [`prune_user_memory.py`](prune_user_memory.py) | Active | Trusted operator CLI for physically pruning expired user memory. | `docs/cross-task-user-memory.md:78`; `docs/governance/remaining-engineering-risks.md:221,229`; `tests/test_prune_user_memory_cli.py:5` |
| [`reembed_semantic_memory.py`](reembed_semantic_memory.py) | Active | Dry-run-by-default operator tool to re-embed hash-fallback semantic memory. | `docs/governance/remaining-engineering-risks.md:89,93`; `tests/test_reembed_semantic_memory.py:12` |
| [`seed_demo_data.py`](seed_demo_data.py) | Active | Deterministic synthetic demo dataset generator used by CI and docs. | `.github/workflows/ci.yml:58,506`; `docs/architecture/README.md:338,459`; `tests/conftest.py:26` |
| [`setup_admin_env.py`](setup_admin_env.py) | Active | Generates local admin credentials in the gitignored env file. | `Makefile:50` |
| [`setup_full_env.py`](setup_full_env.py) | Active | Generates/hardens local full-stack environment and service secrets. | `.github/workflows/java-services.yml:11,25`; `docs/architecture/industrial-release-contract.md:66,67`; `tests/test_setup_full_env_secrets.py` |
| [`verify_full_compose_ci.sh`](verify_full_compose_ci.sh) | Active | Full-stack Docker Compose CI acceptance check. | `.github/workflows/ci.yml:282` |
| [`verify_java_compose_ci.sh`](verify_java_compose_ci.sh) | Active | Java/MySQL/Redis Compose integration smoke and cross-language checks. | `.github/workflows/java-services.yml:118`; `docs/java-microservices.md:60,226,267`; `scripts/verify_java_distributed_ci.py:4` |
| [`verify_java_distributed_ci.py`](verify_java_distributed_ci.py) | Active | Distributed/HA/failure-injection checks invoked by the Java Compose CI script. | `scripts/verify_java_compose_ci.sh:246-311`; `tests/test_java_ci_retry.py:10` |
| [`verify_prod_compose_env.sh`](verify_prod_compose_env.sh) | Active | Validates production Compose fail-closed behavior and startup. | `.github/workflows/ci.yml:492`; `Makefile:56`; `docs/architecture/module-responsibilities-and-acceptance.md:92`; `docs/deploy-checklist-updated.md:70` |

## Verification / Diagnostics / Benchmarks

| File | Lifecycle | Purpose | Evidence (`git grep`) |
| --- | --- | --- | --- |
| [`acceptance_test.py`](acceptance_test.py) | Verification & benchmark | Data acceptance checks (integrity, accuracy, relation, timeliness, business, security). | Self-documented only |
| [`admissions_duplicate_audit.py`](admissions_duplicate_audit.py) | Verification & benchmark | Read-only duplicate-group audit with optional JSON/plan output. | `docs/business/admissions-import-governance.md:189,195,198,201`; `docs/evaluation/final-acceptance-20261206.md:33`; `tests/test_admissions_duplicate_audit.py:14` |
| [`audit_admissions_release.py`](audit_admissions_release.py) | Verification & benchmark | Offline read-only admissions release audit against source hashes and MySQL snapshot. | `docs/architecture/industrial-admissions-evidence.md:67`; `docs/architecture/industrial-release-contract.md:87` |
| [`benchmark_admin_queries.py`](benchmark_admin_queries.py) | Verification & benchmark | Reproducible synthetic SQLite benchmark for admin queries. | Self-documented only |
| [`check_db_stats.py`](check_db_stats.py) | Verification & benchmark | Single-entry live SQLite database status snapshot. | Self-documented only |
| [`quality_report.py`](quality_report.py) | Verification & benchmark | Generates daily/weekly AI reply quality reports. | Self-documented only |
| [`type_check.sh`](type_check.sh) | Verification & benchmark | Strict mypy wrapper (with optional watch mode). | Self-documented only |
| [`validate_data.py`](validate_data.py) | Verification & benchmark | Data validation helper referenced by the deployment checklist. | `docs/deploy-checklist-updated.md:154` |
| [`validate_governor_fail_closed.py`](validate_governor_fail_closed.py) | Verification & benchmark | Deterministic startup/runtime fail-closed validation for the LLM governor. | `docs/PROJECT_STATUS.md:805`; `docs/architecture/llm-resource-governance.md:86`; `docs/validation/harness-e2e-20261205.md:144,169` |
| [`validate_llm_governor_two_process.py`](validate_llm_governor_two_process.py) | Verification & benchmark | Two-process shared-quota validation through Redis. | `docs/PROJECT_STATUS.md:804`; `docs/architecture/llm-resource-governance.md:80`; `docs/validation/harness-e2e-20261205.md:137,168`; `scripts/validate_governor_fail_closed.py:11` |
| [`verify_rag.py`](verify_rag.py) | Verification & benchmark | End-to-end RAG retrieval, token, fallback, and knowledge checks. | Self-documented only |

## Historical One-Off Data Import & Fix Scripts

Retained for reproducibility and reference; not referenced by current CI,
`Makefile`, or production entry points.

| File | Lifecycle | Purpose | Evidence (`git grep`) |
| --- | --- | --- | --- |
| [`auto_update.sh`](auto_update.sh) | Historical one-off | Legacy cron wrapper for the Baidu Gaokao import pipeline. | `scripts/crontab.example:3`; calls `scripts/import_baidu_gaokao.py` at `scripts/auto_update.sh:31,37,44` |
| [`backup_db.sh`](backup_db.sh) | Historical one-off | Legacy SQLite demo backup helper; docs state it is not the MySQL backup tool. | `docs/FAQ-TROUBLESHOOTING.md:7,184,609,615`; `docs/mysql-backup-restore.md:16`; `scripts/mysql_backup.py:3` |
| [`batch_standardize.py`](batch_standardize.py) | Historical one-off | Normalizes 50+ admission batch names into six standard batches. | Self-documented only |
| [`build_highlights.py`](build_highlights.py) | Historical one-off | Extracts high-quality reply snippets from conversation history into highlights. | Self-documented only |
| [`fix_2025_provinces.py`](fix_2025_provinces.py) | Historical one-off | One-off 2025 fix for nine provinces with sparse score data. | Self-documented only |
| [`import_2025_missing_provinces.py`](import_2025_missing_provinces.py) | Historical one-off | One-off 2025 backfill for provinces missing score data. | Self-documented only |
| [`import_baidu_gaokao.py`](import_baidu_gaokao.py) | Historical one-off | Legacy Baidu Gaokao school/score scraper and importer. | `scripts/auto_update.sh:31,37,44`; `scripts/monitor_import.sh:9,10`; `scripts/import_yi_fen_yi_duan.py:348` |
| [`import_career_data.py`](import_career_data.py) | Historical one-off | One-off career/salary/skills data importer. | Self-documented only |
| [`import_enrollment_plans.py`](import_enrollment_plans.py) | Historical one-off | Legacy enrollment-plan scraper/importer with resume and async modes. | Self-documented only |
| [`import_kaoyan_data.py`](import_kaoyan_data.py) | Historical one-off | One-off postgraduate-exam data importer. | Self-documented only |
| [`import_major_scores.py`](import_major_scores.py) | Historical one-off | Legacy major-level admission-score scraper/importer. | Self-documented only |
| [`import_majors_taxonomy.py`](import_majors_taxonomy.py) | Historical one-off | One-off MOE 2024 major taxonomy importer. | Self-documented only |
| [`import_school_rankings.py`](import_school_rankings.py) | Historical one-off | One-off ShanghaiRanking 2024 school ranking importer. | Self-documented only |
| [`import_subject_rankings.py`](import_subject_rankings.py) | Historical one-off | One-off fifth-round subject evaluation ranking importer. | Self-documented only |
| [`import_xizang_data.py`](import_xizang_data.py) | Historical one-off | One-off manual Tibet score-line importer. | Self-documented only |
| [`import_yi_fen_yi_duan.py`](import_yi_fen_yi_duan.py) | Historical one-off | One-off score-to-rank table builder/importer (helpers covered by tests). | `tests/test_yi_fen_yi_duan.py:166,221,271,292,301` |
| [`monitor_import.py`](monitor_import.py) | Historical one-off | Legacy import progress monitor (Python variant). | Self-documented only |
| [`monitor_import.sh`](monitor_import.sh) | Historical one-off | Legacy import progress monitor (shell variant). | Self-documented only |
| [`seed_data.py`](seed_data.py) | Historical one-off | Legacy SQLite seed-data script superseded by `seed_demo_data.py`. | Self-documented only |
| [`setup_ssl.sh`](setup_ssl.sh) | Historical one-off | Legacy/compatibility TLS setup helper, not part of the standard local topology. | `docs/FAQ-TROUBLESHOOTING.md:7,565`; `docs/architecture/module-responsibilities-and-acceptance.md:93`; `docs/deploy-checklist-updated.md:43,44` |
| [`watch_import.py`](watch_import.py) | Historical one-off | Legacy live import progress watcher. | Self-documented only |
