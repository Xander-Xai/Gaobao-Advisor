# Approved business research dispatch

Depends on #184. The operator may now schedule a bounded one-shot dispatcher rather than manually supplying each run ID. It selects only already approved immutable requests matching an explicitly configured dataset, model and image, where approval is either independent operator sign-off or the deterministic low-risk auto-authorization policy (`AUTO_AUTHORIZED`, approver `auto_policy:v1`, recorded in `research_authorization_audit`); high-risk scopes still require independent approval. The existing atomic claim still arbitrates races. A launch attempts at most three tasks (each retains its existing model and sandbox budget); failures and lease loss do not expand that budget. Expired runs commit EXPIRED and are never automatically replayed. No browser or public chat can trigger paid execution directly. Example, after private operator configuration and approval:

```bash
python -m server.agent.admissions_research_dispatch --model openai:APPROVED_MODEL --image sha256:APPROVED_DIGEST --max-tasks 1 --authorize-model-call
```

The operator can invoke it from a trusted scheduler with concurrency limits; no cron or paid call is installed by this PR. A global distributed worker quota, production data and provider execution remain unverified. Tests run against private SQLite fixtures with a stub executor. Parent PR #184 must be integrated before this branch is promoted to master.

The bounded in-process supervisor (`server/agent/research_supervisor.py`) is the
normal consumer of approved TaskRuns when
`ADMISSIONS_RESEARCH_WORKER_ENABLED=true` and full execution readiness (including
model credentials) holds. It polls only APPROVED runs, executes 1–3 per poll
through the same trusted `execute_approved` path, and never creates tasks,
evaluates authorization or calls a model itself. This CLI/dispatcher remains an
operator-controlled path for explicitly scheduled runs; it is not a second
queue, and neither path changes lease, fencing, timeout, expiry or container
cleanup. With the 2026-12-04 governance change the chat request route is
default-on when configured, but dispatch does not grant permissions and does
not make production or real-data acceptance claims.

Single-host worker concurrency: both manual and scheduled paid execution use an
exclusive nonblocking POSIX file lock for the same private journal. A concurrent
worker cannot claim a task or call the provider. Cancellation or expiry does not
release the lock while the local runner is still executing. The lock file must
remain on a local filesystem, in the existing private journal directory; do not
delete or replace it while workers may be alive. This is one-journal/one-host
serialization, not a distributed quota or a guarantee about a remote provider
still processing requests after worker death.
