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
- **Status:** `FIXED` (2026-12-10) — cascade delete added; focused test
  `test_vault_erasure_cascades_semantic_rows`.
- **Blocker / stop:** none for the code path. Physical expiry still relies on
  an operator `prune_expired` run (see T-19); do not add a scheduler service.

## T-13 — Registered item (acceptance retained, deferred)

- **Original evidence:** Owner task list item; exact subject is not present in
  the local public evidence set.
- **Impact / trigger:** unknown until the Owner confirms the subject.
- **Security severity:** unclassified.
- **Delivery priority:** low until a core-path failure is observed.
- **Recommended fix:** none this round; retain acceptance conditions once the
  subject is confirmed.
- **Acceptance / blocker / stop:** deferred per closeout directive (no core
  link failure observed). Stop if it would require an architecture or database
  model change.

## T-14 — Registered item (acceptance retained, deferred)

Same handling as T-13: recorded for completeness, deferred because no core-path
failure is observed and the exact subject is not in the local public evidence.
No code change this round.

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
- **Status:** `FIXED` for the kill-switch (default off) 2026-12-10. Query-string
  token transport remains a tracked follow-up (`PARTIAL`).
- **Blocker / stop:** do not build a new voice authentication system this round.

## T-17 — Verify existing evidence (no redevelopment)

- **Original evidence:** Owner task list item to verify existing evidence.
- **Impact / trigger:** none observed; no core-path failure.
- **Security severity:** n/a.
- **Delivery priority:** low.
- **Recommended fix:** verify only; do not rebuild.
- **Acceptance / blocker / stop:** `VERIFIED_EXISTING` where evidence already
  exists; no new implementation.

## T-18 — Session token lifecycle / revocation

- **Original evidence:** chat session tokens are a deterministic HMAC of the
  session id (`server/auth.py`), with no expiry and no per-token revocation.
- **Impact:** a leaked token grants access to that session until the global
  `SESSION_SECRET` rotates.
- **Trigger:** possession of a leaked session token.
- **Security severity:** medium.
- **Delivery priority:** P2 (design-level).
- **Recommended fix:** version the token with an issued-at time and enforce a
  maximum age, keeping legacy verification for one release. This is NOT a
  one-line change.
- **Acceptance:** tokens expire; old tokens rejected after the window; session
  isolation preserved.
- **Status:** `DEFERRED` (2026-12-10) — requires a token-format change with
  back-compat; not safe to land in a targeted security patch.
- **Blocker / stop:** do not add a new session table or refactor auth in this
  round without a separate Owner decision.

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
- **Status:** `PARTIAL` — vault cascade fixed (T-12); scheduled prune is
  `DEFERRED` to operations; encryption `DEFERRED` (see decision below).
- **Encryption decision:** not added. Current storage protection and
  key-management capability do not justify a new application-layer encryption
  system; revisit only with a documented threat model.

## T-20 — Verify existing evidence (no redevelopment)

Same handling as T-17: `VERIFIED_EXISTING`; no new implementation.

## Owner decisions still needed

1. Confirm the subjects of T-13/T-14 (and T-17/T-20 if distinct from "verify
   existing") so the register can record exact acceptance conditions.
2. Decide whether to pursue T-18 versioned session tokens (design change).
3. Decide whether voice should remain default-off permanently or move the token
   out of the query string and re-enable it for the demo.
4. Decide whether an operator prune schedule for T-19 is provisioned.
