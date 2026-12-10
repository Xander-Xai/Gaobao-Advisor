# Remaining engineering risk register (T-12..T-20)

Scope: public-scope engineering risks carried after the 2026-12-10 closeout
round. This is the single **risk specification** ledger. It does not replace
the live status ledger in [`docs/PROJECT_STATUS.md`](../PROJECT_STATUS.md) or
the evaluation index in [`docs/evaluation/INDEX.md`](../evaluation/INDEX.md).

Classification: every entry here is `PUBLIC_ENGINEERING`. Sensitive
reproduction detail, private audit material and priority analysis stay in the
authorised private workspace; they are not published here.

Status legend: `FIXED`, `PARTIAL`, `DEFERRED`, `BLOCKED`, `VERIFIED_EXISTING`,
`NOT_RUN`, `UNKNOWN`. Production remains **HOLD** regardless of these states.

GB identifiers in this register follow the V1.0 panoramic independent audit
§4.5/§8 (T-13=GB-07, T-14=GB-13, T-17=GB-17, T-20=GB-18/19/20/23). The audit is
preserved in the authorised private evidence archive; a separate local
governance note happens to reuse "GB-07" for a documentation item, which is not
the mapping used here.

## T-12 — Memory vault delete completeness

- **Original evidence:** `DELETE /api/v1/memory/vault` previously removed only
  structured `user_memory_entries` and the vault row, while
  `semantic_memory_entries` shares the same `vault_id` foreign key.
- **Impact:** a user-requested vault erase could be incomplete (orphaned
  semantic rows) or fail a foreign-key check on MySQL when semantic rows exist.
- **Trigger:** user memory enabled and the vault owner has semantic rows.
- **Security severity:** medium (privacy erasure completeness). Not reachable
  by default: `USER_MEMORY_ENABLED` defaults false and semantic entries require
  `SEMANTIC_MEMORY_ENABLED`.
- **Delivery priority:** P1 for correctness of an advertised delete.
- **Recommended fix:** cascade-delete semantic rows for the same vault inside
  the erase transaction, before deleting the vault. No schema change.
- **Acceptance:** vault erase returns `deleted_semantic_entries`, both
  `user_memory_entries` and `semantic_memory_entries` are zero for the vault,
  repeated erase is a clean 401/404, and no foreign-key error occurs.
- **Status:** `FIXED` (2026-12-10) — cascade delete added; SQLite test
  `test_vault_erasure_cascades_semantic_rows` plus a real-MySQL FK test
  `tests/test_memory_mysql.py::test_vault_erasure_cascades_semantic_rows_on_mysql`
  (structured + semantic rows deleted, other vault untouched, repeated erase is a
  clean unauthorized failure).
- **Blocker / stop:** none for the code path. Physical expiry still relies on
  an operator `prune_expired` run (see T-19); do not add a scheduler service.

## T-13 — SSE reliability (GB-07)

- **Original evidence:** `server/routes/chat.py` streamed SSE without a
  heartbeat; `nginx*.conf` read timeouts are long; a disconnect did not stop
  downstream `asyncio.to_thread` work; there was no active-connection bound.
- **Impact:** a silent stream can hold a connection open, and a disconnected
  client can still trigger model/DB work. Public deployment adds cost/DoS risk.
- **Trigger:** slow graph/model/DB step or a client that disconnects mid-answer.
- **Security severity:** medium (availability/cost).
- **Delivery priority:** P2.
- **Status:** `FIXED` (2026-12-10 V4). `chat.py` now wraps the SSE generator in a
  heartbeat producer (`SSE_HEARTBEAT_SECONDS`, default 15s), reserves a
  per-process stream slot (`SSE_MAX_ACTIVE_CONNECTIONS`, default 64) and returns
  503 when full, releases the slot in `finally` plus an idempotent
  `BackgroundTask`, and cancels the producer on disconnect. A producer task keeps
  the heartbeat independent of a slow graph/model call.
- **Tests:** `tests/test_sse_reliability.py` (heartbeat during silence,
  cancellation release, per-process limit, idempotent release);
  `tests/test_chat_sse.py` regression.
- **Limit / stop:** cancellation stops further downstream work but cannot
  force-stop a Python thread already running inside `asyncio.to_thread`. The
  in-process counter is **not** distributed capacity governance; do not describe
  it as cluster-wide SSE capacity. Nginx timeout tuning is not claimed as a fix.

## T-14 — Embedding fallback consistency (GB-13)

- **Original evidence:** `_FallbackEmbedding.embed` returned local hash vectors
  while exposing the primary provider's `model_id`. Writes during an outage were
  stored as provider rows; after recovery the 1536-d query skipped the 384-d
  rows, and while the outage persisted, hash vectors could be labelled as the
  provider model.
- **Impact:** memory written during a provider outage is not retrievable after
  recovery, and model attribution in storage is wrong. Feature is default off.
- **Trigger:** configured MiniMax embedder plus a provider error and fallback.
- **Security severity:** low-medium (correctness/privacy attribution).
- **Delivery priority:** P2.
- **Status:** `FIXED` (2026-12-10 V4). The fallback tracks the effective model
  per call; writes persist the real `embedding_model` (`hash-v1`) and the real
  dimension; retrieval filters by the query's effective model, so different
  vector spaces are never compared.
- **Tests:** `tests/test_semantic_memory.py::test_fallback_embedding_reports_effective_model_per_call`
  and `::test_fallback_rows_are_tagged_and_never_cross_compared`.
- **Limit / stop:** fallback rows are not automatically re-embedded. The
  operator tool `python -m scripts.reembed_semantic_memory` is dry-run by
  default, refuses to write while the provider is still falling back, updates
  only `hash-v1` rows and is idempotent. Applying it to a live index still
  requires an explicit `--apply`; tests use a synthetic database only.
  `tests/test_reembed_semantic_memory.py` covers dry-run, apply and fail-closed.

## T-15 — Report cover authenticated display

- **Original evidence:** `GET /api/v1/report/{id}/cover.svg` requires a Bearer
  session token (`server/report/routes.py`), but the Vue cover rendered it via a
  plain `<img src>`, which browsers send without `Authorization`.
- **Impact:** a legitimately authenticated owner saw a broken cover (401).
- **Trigger:** viewing a generated report in the browser.
- **Security severity:** low (functional/UX); auth itself was correct.
- **Delivery priority:** P1 (core demo link).
- **Recommended fix:** fetch the SVG with the Bearer token as a blob and bind
  the blob URL; never weaken auth or put the token in the URL.
- **Acceptance:** owner sees the cover; no token in URL/history; backend auth
  unchanged (`tests/test_report_auth.py` still 401/401/200).
- **Status:** `FIXED` (2026-12-10) — `ReportCover.vue` blob fetch + component
  test; `ReportView` passes the session token.
- **Blocker / stop:** do not relax auth or add a public cover endpoint.

## T-16 — Voice ticket / channel exposure

- **Original evidence:** `WS /ws/call` accepted connections without an
  operational kill-switch; the documented `VOICE_ENABLED` flag was not read in
  code, and the session token was passed in the query string.
- **Impact:** the placeholder ASR/TTS path was reachable by default; a token in
  a URL can leak to proxy/access logs.
- **Trigger:** opening the voice WebSocket on a default (non-industrial) run.
- **Security severity:** medium (unreleased feature + token in URL).
- **Delivery priority:** P1; voice is outside the Owner demo scope.
- **Recommended fix:** wire `VOICE_ENABLED` (default off) and close the socket
  with 1008 unless explicitly enabled. Moving the token out of the query string
  is a follow-up.
- **Acceptance:** default run closes `/ws/call` (1008); enabling the flag
  restores existing behaviour; no new voice auth stack.
- **Status:** `FIXED` (2026-12-10 V4). The default-off kill switch is retained.
  The browser now authenticates with an explicit first WebSocket frame (session
  token never in the URL); the legacy `?token=` transport is opt-in only via
  `VOICE_ALLOW_QUERY_TOKEN=false` by default. The server rejects
  timeout/missing/cross-session/invalid first frames with 4001 before processing
  any business frame.
- **Tests:** `tests/server/routes/test_voice_routes.py` (timeout, cross-session,
  query-token-off, authenticated injection path).
- **Blocker / stop:** do not build a new voice authentication system. The bearer
  session token still has no expiry (T-18) and voice remains default off.

## T-17 — Documentation consistency (GB-17)

- **Original evidence:** `docs/PROJECT_STATUS.md` carried a stale
  master/merge/release-delta snapshot (claiming the remediation branch was not
  merged and master was `386c62b`); ADR-008 described a SQLite-default topology
  that no longer matches the full-stack Compose path; this register mislabelled
  T-13/T-14/T-17/T-20 as "subject unknown"; old plan text referenced the
  removed `tasks/todo.md`.
- **Impact:** readers and agents can misjudge the current branch, release and
  capability state.
- **Security severity:** low (documentation/accuracy).
- **Delivery priority:** P2.
- **Status:** `FIXED` (2026-12-10 V4). `PROJECT_STATUS.md` now records master
  `4af4ad4`, the merged PR #273, the recalculated `v3.4.2` delta and the
  corrected risk-register mapping; the #147 disposition no longer contradicts
  the recorded Skills/Memory A/B results (only independent review and UAT
  remain); ADR-008 carries a current-topology update; the dual-ledger marker was
  already fixed in `repository-status-2026-11-07.md`; deleted `tasks/todo.md`
  has no current tracked reference.
- **Tests / acceptance:** documentation review, link/path check and
  `git diff --check`. Do not create a second status ledger.

## T-18 — Session token lifecycle / revocation

- **Original evidence:** chat session tokens are a deterministic HMAC of the
  session id (`server/auth.py`), with no expiry and no per-token revocation.
- **Impact:** a leaked token grants access to that session until the global
  `SESSION_SECRET` rotates.
- **Trigger:** possession of a leaked session token.
- **Security severity:** medium.
- **Delivery priority:** P2 (design-level).
- **Minimal design (proposed, not implemented):** sign a versioned token
  `v2.<issued_at_unix>.<hmac(secret, session_id + issued_at)>`; verification
  accepts a `v2` token within `SESSION_TOKEN_TTL_SECONDS` and the existing
  64-hex token during a compatibility window, then the legacy form is removed.
  No new session table; every worker must already share `SESSION_SECRET`.
- **Impact / rollback:** a token-format change with a legacy acceptance window
  avoids forced logout; rollback is restoring legacy acceptance or the prior
  code. Tampering and unknown prefixes fail closed.
- **Tests required:** issue/verify, expired rejection, legacy acceptance during
  the window, tamper/unknown prefix, cross-worker verification with the same
  secret.
- **Java identity domain:** admin tokens come from `CATALOG_ADMIN_TOKENS` with
  no TTL/revocation; `admin` subsumes every role; approve/publish do not require
  a different actor from the creator. Role separation is not person separation
  or two-person review. A distinct-approver check is implementable from the
  existing `created_by`/`approved_by`/`published_by` columns but would break the
  single-token demo, so it is an explicit Owner decision rather than a silent
  default change.
- **Status:** `BLOCKED_OWNER` / `DEFERRED` for **per-token revocation** (2026-12-10).
  **V5.1 (2026-12-11) partial remediation:** `server/auth.py` now issues
  `v1.<expires_at_unix>.<hmac(secret, session_id + expires_at)>` tokens with an
  explicit TTL (`GAOBAO_SESSION_TOKEN_TTL_SECONDS`, default 7 days), rejects
  expired tokens, and denies the legacy deterministic token by default. A
  bounded migration window accepts it only when explicitly enabled
  (`GAOBAO_SESSION_TOKEN_ALLOW_LEGACY`) **and** a valid future cutoff epoch is
  configured (`GAOBAO_SESSION_TOKEN_LEGACY_CUTOFF`); a missing, invalid or
  expired cutoff fails closed. Global invalidation remains available by
  rotating `SESSION_SECRET`. **Per-session revocation is not implemented** and
  needs a session-store/schema decision; do not add a session table, full IAM, or
  refactor auth without a separate Owner decision.
- **Blocker / stop:** do not add a new session table, full IAM, or refactor auth
  in this round without a separate Owner decision.

## T-19 — Memory privacy retention

- **Original evidence:** structured and semantic memory are per-vault and
  gated by `USER_MEMORY_ENABLED` / `SEMANTIC_MEMORY_ENABLED` (both default
  false). Expiry is enforced on read; physical deletion requires
  `prune_expired`, which has no scheduler. `erase_live_session_data` does not
  touch vault memory (separate identity).
- **Impact:** expired rows persist physically until an operator cron; users may
  not expect session erase and vault erase to be separate.
- **Trigger:** memory enabled and no operator prune run.
- **Security severity:** low-medium (bounded, opt-in, read-filtered).
- **Delivery priority:** P2.
- **Recommended fix:** document the vault vs session erase split and wire
  `prune_expired` into existing operational scheduling. Do not add application
  field encryption without a threat model and key-management decision.
- **Acceptance:** expiry is documented; declared erasure paths remove their
  rows; no new service.
- **Status:** `PARTIAL` — vault cascade fixed (T-12). Structured
  `user_memory.prune_expired` is exposed through the operator CLI
  `python -m scripts.prune_user_memory`; semantic rows are pruned only with
  `--include-semantic` while `SEMANTIC_MEMORY_ENABLED` is on (otherwise the CLI
  prints `SKIPPED_DISABLED`). Both are bounded, idempotent and delete only
  expired rows. A daily cron example is added to `scripts/crontab.example`;
  installing/monitoring it remains an operator deployment step (not claimed as
  executed here). Session erase and
  vault erase remain separate identities. Encryption `DEFERRED` (see decision
  below). PRIVACY.md documents the split, read-time filtering and backup limits.
- **Tests:** `tests/test_prune_user_memory_cli.py` (opt-in, disabled skip,
  no call without flag) and `tests/test_cross_task_user_memory.py` expiry test.
- **Encryption decision:** not added. Current storage protection and
  key-management capability do not justify a new application-layer encryption
  system; revisit only with a documented threat model.

## T-20 — Runtime details (GB-18/19/20/23)

### T-20-A — Redis client close (GB-18)

- **Original evidence:** `RedisQueue` set `_client = None` on ping/enqueue/dequeue
  failures without calling `close()`, and a failed connect could drop the local
  client without closing it.
- **Status:** `FIXED` (2026-12-10 V4). Failure paths call an idempotent
  `close()`; a failed connect closes the just-created client.
- **Tests:** `tests/test_queue_idle_timeout.py::test_transport_failure_closes_pooled_client`
  and `::test_ping_failure_closes_pooled_client`.

### T-20-B — Report 401/404 (GB-19)

- **Original evidence:** an authenticated caller could distinguish "not found"
  (404) from "not yours" (401).
- **Assessment:** report ids are random `uuid4` values (`server/report/models.py`),
  not enumerable, and no report content is exposed. Standard auth semantics
  (401 for missing/invalid credentials) are retained rather than collapsed to a
  misleading 404.
- **Status:** `VERIFIED_EXISTING` (2026-12-10 V4); no code change.

### T-20-C — SSRF (GB-20)

- **Original evidence:** `check_ssrf` had no call site.
- **Assessment:** no user-controllable outbound URL exists. The only outbound
  HTTP call in `server/` is the semantic-memory embedding provider, whose base
  URL is operator configuration, not request input. Prompt injection remains a
  separate input-screening concern.
- **Status:** `VERIFIED_EXISTING` (2026-12-10 V4). Do not add a network feature
  just to call the helper.

### T-20-D — Publish count semantics (GB-23)

- **Original evidence:** the service inferred "inserted" from
  `INSERT ... ON DUPLICATE KEY UPDATE` affected rows (`== 1`), but Connector/J
  `useAffectedRows` changes 0/1/2 semantics; an unchanged republish could be
  counted as an insert.
- **Status:** `FIXED` (2026-12-10 V4.1). Insert-vs-update is now decided by the
  database unique key itself, not by any pre-flight `SELECT` and not by the
  ambiguous `INSERT ... ON DUPLICATE KEY UPDATE` affected-row count. The
  repository attempts a plain `INSERT`; the statement that succeeds inserted the
  row, and a concurrent writer for the same business key blocks on the
  uncommitted row, then fails with a duplicate-key error once the winner
  commits. The loser is resolved with an `UPDATE` that keeps the legacy
  `COALESCE` semantics for optional columns, and is reported as an update.
- **Why this closes the concurrency residual:** the previous existence
  pre-check ran at `Isolation.READ_COMMITTED`; two simultaneous publishers could
  both read the new key as "absent" and both count a single inserted row as an
  insert (the loser's no-op upsert is reported as affected=1 under Connector/J
  found-rows mode). The atomic unique-key arbitration removes the pre-check
  entirely, so the counters match the rows actually written. No global
  isolation change or distributed lock was introduced.
- **Tests:** `AdmissionImportServiceTest` covers the sequential
  insert/update classification. `AdmissionImportMySqlIT` adds
  `concurrentPublishOfSameNewBusinessKeyWritesOneRowWithHonestCounts`: two
  different approved batches race to publish the same brand-new business key,
  aligned by a barrier at the upsert entry. It asserts exactly one row,
  `sum(inserted)=1`, `sum(updated)=1`, and matching publish logs/audit rows. The
  same test fails on the pre-V4.1 pre-flight code with `expected: 1 but was: 2`
  (real MySQL 8.4 reproduction). An unchanged sequential republish and the
  school-level (`major_id IS NULL`) unique key still count as updates.
- **Limit / stop:** counts are a per-batch audit metric over one database, not a
  distributed exactly-once guarantee. Multi-row publishes with overlapping keys
  in different orders can still deadlock at the row level; that is the normal
  transactional-retry boundary and is not claimed as retried automatically.

## Owner decisions still needed

The T-13/T-14/T-17/T-20 subjects were recovered from the V1.0 panoramic audit
§8 (GB-07, GB-13, GB-17 and GB-18/19/20/23) and are no longer unknown.

1. Decide whether to implement per-session token **revocation** (T-18). Token
   expiry already landed in V5.1; only revocation needs a session-store decision.
2. Decide whether voice should be re-enabled for a demo now that the browser
   uses first-frame auth (`VOICE_ENABLED` still defaults off).
3. Decide whether an operator prune schedule for T-19 is provisioned.
4. Decide whether persisted `hash-v1` memory rows need a one-off re-embedding
   migration after a provider recovery.
