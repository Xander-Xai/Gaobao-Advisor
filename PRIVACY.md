# Privacy and data handling

This document describes repository behavior and configuration boundaries. It
is not a legal privacy notice, data-processing agreement or compliance
certification. Anyone deploying the software for real users must provide their
own notice, lawful basis, retention schedule and operational controls.

## Data processed by the application

Depending on enabled features and the deployment database, the application may
store:

- synthetic or operator-supplied school, major, admissions, enrollment-plan
  and source-manifest data;
- anonymous conversation messages, extracted profile slots and query state;
- admin audit and data-quality job records;
- generated reports associated with an authorized session;
- versioned conversation-compression snapshots;
- optional, explicitly created cross-task preference entries;
- private research TaskRun metadata and bounded aggregate reports.

The standard local Compose setup is synthetic and local to the deployment. A
database or report path being gitignored does not make its contents encrypted,
automatically deleted or safe to expose.

## Sessions, access and deletion

Anonymous Chat sessions use a server-issued ID and an HMAC bearer token scoped
to that session. This is a capability, not a verified account or real-world
identity. Deployment operators are responsible for protecting signing secrets,
database access, backups and transport.

`DELETE /api/v1/profile/{session_id}/data` removes eligible live session
records. `DELETE /api/v1/memory/vault` revokes and removes the separately
opted-in cross-task preference vault. Session deletion does not guarantee
deletion from database backups, filesystem snapshots, logs, in-flight model
requests or external providers, and it does not delete the independent memory
vault. Operators must set retention and backup expiry rules appropriate to
their deployment.

## Context snapshots and long-term preferences

The standard local synthetic profile can enable bounded conversation
compression and AES-GCM-protected snapshot rows. Snapshots are derived context,
not authoritative admissions evidence; original dialogue is still canonical
conversation state. Key loss/rotation can invalidate snapshots. Snapshot
encryption does not encrypt every conversation record, database backup, log or
provider request.

Cross-task preference memory is separate, explicit opt-in and disabled by
default. The stored credential is hashed, but preference content is not
currently encrypted at rest by this feature. Do not enable it for real personal
data until identity binding, encryption, retention and privacy review have been
completed.

Expired preference rows are filtered on read, but physical deletion is not
automatic: an operator runs the bounded, idempotent prune command
`USER_MEMORY_ENABLED=true python -m scripts.prune_user_memory` (add
`--include-semantic` to prune expired semantic rows when that subsystem is
enabled). A daily example is provided in `scripts/crontab.example`; installing
it remains an deployment decision. Vault erase removes the vault's structured
and semantic rows; session erase and vault erase remain separate identities.
Backup retention is governed by the operator's backup policy and is not removed
by an application delete.

When the embedding provider recovers, `hash-v1` fallback rows are not compared
with provider vectors. An operator may migrate them explicitly with the dry-run
first tool `python -m scripts.reembed_semantic_memory` (add `--apply` to write);
it refuses to write while the provider is still falling back.

## External model and telemetry processing

When an operator configures an LLM provider, ordinary consultation prompts and
the context assembled for generation may be sent to that provider. The
approved research Worker can send the authorized research request and relevant
retrieved evidence to its configured model provider after separate operator
approval. Provider retention, residency, training use, deletion and security
terms are outside this repository's control; review them before transmitting
personal or restricted data.

TypeSafe Jev semantic routing (default-on when configured): when
`TYPESAFE_API_KEY` is configured (and `GAOBAO_ROUTING_JEV_ENABLED` is not set to
`false`), every eligible chat message sends the raw user message text and a
whitelisted scene label (`gaokao` / `kaoyan` / `career` / `general`) to
TypeSafe's Jev endpoint (`https://api.typesafe.ai/v1/systemone`).
No session id, token, conversation history or profile fields are sent; raw text
is not logged. The feature is disabled in the industrial profile and without a
key, bounded by the shared LLM governor and turn budget, and never bypasses the
deterministic evidence or research-approval gates. Operators not wanting this
processing can set `GAOBAO_ROUTING_JEV_ENABLED=false`. TypeSafe's retention,
residency and training terms are outside this repository's control; review them
before enabling it for personal or restricted data.

Sentry is optional and only active when explicitly configured by the deployer.
No repository analytics endpoint or default telemetry credential is shipped.
Operators must review the configured SDK capture and redaction behavior before
using real data. Do not log raw student prompts, provider exception bodies,
tokens or credentials.

## Synthetic and operator-supplied data

The checked-in sample data and knowledge corpus are labeled synthetic and must
not be used to make real admissions decisions. Deployers who import external
data are responsible for documented rights, source provenance, accuracy,
security, access control and deletion. A manifest or hash is traceability
metadata; it does not itself prove legal authorization or source authenticity.

## Historical Git objects

A removed database remains accessible in an older public Git object, as
documented in [SECURITY.md](SECURITY.md) and Issue #58. The repository did not
rewrite published history; current-tree removal is not a history purge. In a
live check on 2026-11-28, the previously documented commit/blob API paths and
raw-content URL returned 404, and the default branch did not contain the
removed path; this does not prove that external caches or backups were purged.
