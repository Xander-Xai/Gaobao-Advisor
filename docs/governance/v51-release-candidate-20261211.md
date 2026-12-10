# V5.1 Release Candidate — v3.4.4 (local only)

**Status:** `CANDIDATE_READY` (local worktree) — **NOT** tagged, **NOT** pushed,
**NOT** released. Publication requires explicit Owner authorization and the
remote steps below. Production remains **HOLD**.

- Candidate version: `3.4.4` (bumped in `server/__init__.py`, `pyproject.toml`,
  `openapi.json`, `openapi.yaml`; guarded by `tests/test_version_consistency.py`)
- Base: `master` = `d55f7459c37ab4dac92489d09009cfc5a54431d6` (PR #276 / V4.1)
- Branch: `v5.1-closeout` in an isolated worktree; main checkout untouched
- Previous published release: `v3.4.3` = `5828036`

## What the candidate contains

- V4 (#275 `b5e4519`) and V4.1 (#276 `d55f745`) changes, previously merged but
  unreleased.
- V5.1 closeout: F06 governor coverage, F19 industrial fail-closed, F23 privacy
  logging, F09 bounded session-token expiry, F07/F08 CI/coverage evidence,
  F01/F02/F12/F13/F15/F17/F18 documentation fixes, README restructure.
- See `CHANGELOG.md` → "v3.4.4 — V5.1 closeout candidate".

## Local verification (bound to the candidate SHA recorded in the final receipt)

| Gate | Result |
|---|---|
| Version consistency (`test_version_consistency.py`) | run locally |
| Deterministic Python unit/integration subset | run locally |
| Frontend type-check/build | see final receipt |
| MySQL / Redis integration | **NOT_RUN** (no host MySQL client/Redis server; CI job config fixed) |
| Java unit/IT | **NOT_RUN** (no host JDK; workflow unchanged except label) |
| Docker compose smoke / image build | **NOT_RUN** (not executed this round) |
| No-key full-stack demo | **NOT_RUN** in this environment (documented steps) |
| Security scan (gitleaks/CodeQL) | **NOT_RUN** locally; remote CI owns it |
| Redistribution gate | remote CI owns it |
| SBOM / image signing | **NOT_RUN** (release workflow, requires remote tag) |

## Remote verification steps (require Owner authorization; not executed)

1. Push `v5.1-closeout` and open a PR; wait for required checks (Lint, Test
   3.10/3.11, MySQL+Redis, Security Audit, Secret Scan, Frontend Quality Gate,
   No-Key Container, Redistribution Gate, Full Compose E2E, CodeQL, Analyze).
2. Confirm the integration job now executes `test_memory_mysql.py`,
   `test_mysql_null_major_unique.py`, `test_mysql_guard.py`, and that the
   `coverage-report` artifact contains `coverage.xml` + `htmlcov/`.
3. Build/publish the image and record the digest; generate CycloneDX SBOM.
4. Create annotated tag `v3.4.4` and GitHub Release using the CHANGELOG entry;
   verify SBOM asset + signed image digest in release notes.
5. Post-release smoke: no-key compose demo + `/api/v1/health` = `SYNTHETIC_DEMO`.

## Rollback

The candidate is additive and version-only at the release layer. If a remote
gate fails: do not tag; fix forward on the branch. If a tag was already created,
revert the tag/release (do not rewrite history) and keep the previous `v3.4.3`
release as the latest.

## Known limitations carried into the candidate

- F09: per-session token **revocation** is not implemented (BLOCKED_OWNER; needs
  a session-store schema decision). Expiry + legacy migration window are in.
- F05: Java import → Python industrial lineage boundary is documented, not fully
  bound at row level (ACCEPTED_LIMITATION).
- F04/F21/F16/F25/F26/F20/F22/F14/F24: see the V5.1 freeze matrix in the private
  closeout workspace.
