# CodeQL #33 assessment — `py/clear-text-storage-sensitive-data`

- Alert: #33, rule `py/clear-text-storage-sensitive-data`, severity error.
- Location: `scripts/setup_full_env.py` (`ADMIN_USERS_JSON` generation).
- Baseline: `8e91f74` (v3.2.2). Status at audit: open on `master`.

## What is actually written

`scripts/setup_full_env.py` accepts the admin password from
`--admin-password` / `GAOBAO_ADMIN_PASSWORD` and writes only:

```
pbkdf2_sha256$<iterations>$<salt_hex>$<digest_hex>
```

produced by `server.admin.auth.hash_password`:
PBKDF2-HMAC-SHA256, 600,000 iterations, 16-byte random salt
(`hashlib.pbkdf2_hmac`). The plaintext password is **never** written to the
file, stdout, stderr, or logs. This is the standard salted password-hash
representation, not clear-text secret storage.

Evidence: `tests/test_setup_full_env_secrets.py`
(`test_password_hash_is_written_but_plaintext_is_not`).

## Hardening applied in this round

The previous implementation did `Path.write_text(...)` and then `chmod(0600)`,
leaving a short window where a newly created file could have default
permissions, and it would follow a pre-existing symlink at the destination.

`_atomic_private_write()` now:

1. creates a same-directory temp file with `os.open(..., O_WRONLY|O_CREAT|O_EXCL, 0o600)`;
2. writes + `fsync`;
3. `os.replace()` onto the destination (atomic; replaces a symlink rather than
   writing through it);
4. removes the temp file on failure.

`tests/test_setup_full_env_secrets.py` additionally asserts the file is `0600`,
that a pre-existing symlink target is not overwritten, and that a group-readable
existing file is rewritten to `0600`.

## Verdict and recommended disposition

- **Verdict: false positive** for `py/clear-text-storage-sensitive-data` — the
  persisted value is a salted, iterated PBKDF2 digest, and the plaintext is
  never stored. CodeQL cannot see through the custom `hash_password()` helper,
  so taint from the password argument reaches the file-write sink.
- **Recommended disposition:** dismiss alert #33 as *false positive* with the
  justification above once a credential with `security_events` write scope is
  available. The current automation token only has `repo` scope, so the alert
  is **not** auto-dismissed; this document is the auditable rationale.
- This is not a bypass: no field was renamed, no string was split, and no
  CodeQL configuration was changed to hide the sink. The write path was
  genuinely hardened.

## Residual, documented limits

- `.env.full` also holds generated DB/Redis/API secrets for a **local-only**
  full-profile stack. It is mode `0600` and gitignored; it is never committed.
- Production admin identity bootstrap/UAT remains an external item (see the
  open production-authorization issues); this script is a local dev helper.

## Final round disposition (2026-12-06)

The earlier blanket "false positive" verdict was too narrow. The alert has two
components:

1. **Admin password → PBKDF2 hash (false positive in substance).** Only
   `pbkdf2_sha256$<iterations>$<salt>$<digest>` is written; no admin plaintext
   reaches disk/stdout/stderr. This is a salted, iterated password hash, not a
   clear-text secret.
2. **Generated local-stack service secrets (true positive by the rule).**
   `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD`, `CATALOG_READ_PASSWORD`,
   `CATALOG_WRITE_PASSWORD`, `ADMIN_TOKEN_SECRET`, `SESSION_SECRET` and the
   snapshot key are generated and written to `.env.full`. The file is local,
   gitignored, mode `0600` from creation, and production is HOLD. They are
   nonetheless clear-text credentials on disk.

Hardening in this round:

- Main write path uses `O_CREAT|O_EXCL` temp file at `0600`, `fsync`, atomic
  `os.replace`, and does not write through a pre-existing symlink.
- The `--add-java-reader` append path was moved to `O_NOFOLLOW` + atomic
  rewrite with the same permissions.

Disposition status: **open on `master`, not dismissed.** The current GitHub token
scopes are `admin:public_key, gist, read:org, repo`; there is **no
`security_events` scope**, so a code-scanning alert dismissal cannot be performed
by this automation. Correct options for a repository administrator:

- after merge, re-run CodeQL on the default branch. If the alert auto-closes
  because the data flow changed, record that state; or
- dismiss as **"won't fix"** with the rationale above (local-only, gitignored,
  `0600`, production HOLD, admin value is a KDF hash), recording the code SHA,
  rule, reviewer and timestamp.

Do not close CodeQL, hide field names, or narrow the scan to make the alert
disappear.


## Post-merge result (v3.3.0, 2026-12-06)

After PR #255 merged to master (`7f0c0a2`), the default-branch CodeQL workflow
re-scanned the changed data flow. Alert #33 is now `state=fixed` and the open
code-scanning alert count is **0**. No manual dismissal was required.
