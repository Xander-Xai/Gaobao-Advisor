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
