# Project status and acceptance ledger

This is the single maintained status entry for Gaobao Advisor. It describes the
checked-in implementation and evidence boundaries, not a promise of production
service. Verify live GitHub state at the time of use; do not copy old audit
snapshots as current status.

## Current status (G04.6 freeze 2026-12-08; demo remediation 2026-12-09; closeout 2026-12-10; V4/V4.1 merged 2026-12-10; V5.1 closeout 2026-12-11; dependency-security remediation merged 2026-12-15; PR #279–#283 merged; 18-dimension closeout + Release v3.4.4 2026-12-28; P2 hygiene & supply-chain hardening PR #286–#290 merged, Release v3.4.5 + post-release/governance PR #291–#292 merged 2026-12-29)

- **Semantic request routing (TypeSafe Jev, 2026-12-31; local working tree, not yet merged):**
  `server/agent/jev_routing.py` is the default first-pass chat router when
  `TYPESAFE_API_KEY` is configured (`GAOBAO_ROUTING_JEV_ENABLED=false` disables;
  industrial profile always disabled), with deterministic seven-path
  `classify_request` as fail-closed fallback and hard-gate owner. Gated Jev
  routes may replace deterministic labels; `REFUSE`/`CLARIFY`, post-graph
  `POLICY_RAG` evidence, research capability/authorization, security scan,
  `amodel_call` governance and `TaskBudget` remain authoritative. Local
  verification: `pytest tests/` **2360 passed / 67 skipped / 3 xfailed**,
  coverage 78.15%; changed Python files pass Ruff 0.16.10. Live TypeSafe
  evaluation is **`NOT_RUN`** (no key used); production remains **`HOLD`**.

- **Post-release sync & repository governance (2026-12-29, PR `#291`–`#292`):**
  PR `#291` (`3638ca8ef5f2d7d4f9642ad9e2820b3eaa0b0471`, 16/16 checks green;
  `master` [CI `52351706506`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52351706506)
  and [CodeQL `52351706482`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52351706482)
  green) synced `README.md`, `CHANGELOG.md`, `docs/PROJECT_STATUS.md`, and
  `docs/FAQ-TROUBLESHOOTING.md` to published Release `v3.4.5`, and posted
  matching baseline-sync comments on all 6 open external-validation Issues
  (`#104/#147/#204/#216/#219/#220`, kept `OPEN`). PR `#292`
  (`971739a975e7aeb83a5cf71c7bdf1ce8ce809065`, 16/16 checks green; `master`
  [CodeQL `52362685679`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52362685679)
  green) redesigned `README.md`, added `CODE_OF_CONDUCT.md` (Contributor
  Covenant v2.1; GitHub Community Profile **85% → 100%**), aligned
  `TUTORIAL.md` casing, and added navigation links in `docs/README.md`. Remote
  merge policy is tightened to **squash-only** (`delete_branch_on_merge=true`;
  16 required checks, `strict: true`, and `enforce_admins: true` unchanged).
  Production remains **`HOLD`**.
- **Formal Release `v3.4.5` (2026-12-29):** includes merged PRs
  `#286` (`10a694a`, CI paths / Ruff rationale / `ws` fix), `#287` (`6b464db`,
  silent fallback warnings / supervisor cancel await / ORM docstring / dead-file
  cleanup), `#288` (`59c17f7`, `scripts/README.md` 50-file index /
  `requirements.lock` 2,820 SHA-256 hashes / digest-pinned Python base images /
  `Dockerfile.research-worker` OS upgrade), `#289` (`e0c643c`, `jsdom`
  `25.0.1` → `29.1.1`, full `npm audit` **0 vulnerabilities**), and release
  PR `#290` (`8ed96f1e9207bb067ee0fd7e4ecd30c4a257e486`, `chore(release):
  prepare v3.4.5 patch release (PR #286-#289)`), plus `WP05-13`
  branch-protection hardening (**13 → 16** required checks, `strict: true`).
  Exact-SHA workflows on `8ed96f1` passed:
  [CI `52346990267`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52346990267)
  (12/12), [CodeQL `52346990354`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52346990354)
  (3/3), [Java Services `52347028597`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52347028597)
  (3/3, including `java-compose-smoke`), dry-run Release
  [`52347028502`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52347028502)
  (`success`; publish job `skipped`), and publish Release
  [`52347615149`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52347615149)
  (3/3 `success`). Annotated tag **`v3.4.5`** points to `8ed96f1`.
  Published GitHub Release:
  [`v3.4.5`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.4.5)
  (`2026-12-28T17:29:38Z`), signed image
  `ghcr.io/xander-xai/gaobao-advisor@sha256:c9c2f05873a7e2b6a2a1993bcfdd366ea606141520311447ae92020e9de890e6`
  (Cosign keyless OIDC; Trivy HIGH/CRITICAL gate passed; no SLSA provenance
  attestation), CycloneDX SBOM asset
  `sbom-8ed96f1e9207bb067ee0fd7e4ecd30c4a257e486.json` (`1,528,261` bytes,
  `sha256:12a8c87303abbc47f3fcfea80b9ed4e4a4b5c36bdc113340d7f226f747bd51bf`).
  Pre-release `master` `e0c643c` passed
  [CI `52345243419`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52345243419)
  (12/12) and [CodeQL `52345243703`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52345243703).
  **Governance:** `FROZEN`. **Engineering/Demo:** `PASS`. **Version:**
  `RELEASED (v3.4.5)`. **Production:** **`HOLD`** (6 external acceptance
  Issues `#104`, `#147`, `#204`, `#216`, `#219`, `#220` remain **`OPEN`**).
- **Prior Formal Release `v3.4.4` (2026-12-28, superseded by `v3.4.5`):** PR `#284`
  (`closeout/engineering-delivery-20261228`, exact PR head `4f7a48c`, **19/19**
  checks green) was squash-merged into `master` as **`df87f31622364315ed85f5a00508a8ab4e4f7475`**.
  All three default-branch workflows on `df87f31` passed:
  [CI `52298112309`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52298112309),
  [CodeQL `52298112366`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52298112366),
  and [Java Services `52298112420`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52298112420)
  (including `java-compose-smoke`). Annotated tag **`v3.4.4`** points to
  `df87f31` (never moved); dry-run Release
  [`52299661707`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52299661707)
  and publish Release
  [`52300173494`](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52300173494)
  both succeeded. Published GitHub Release:
  [`v3.4.4`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.4.4)
  (`2026-12-28T13:02:20Z`), signed image
  `ghcr.io/xander-xai/gaobao-advisor@sha256:17a99d0d6d1f65706eb76b40cf02ff049281420ef8c3bf86f92add597ac2af7d`
  (Cosign keyless OIDC; Trivy HIGH/CRITICAL gate passed), CycloneDX SBOM asset
  `sbom-df87f31622364315ed85f5a00508a8ab4e4f7475.json` (`1,528,261` bytes,
  `sha256:a4241dac72b1cec1d403dd850d5cacf25862713d5c1203ba684115ef7fe98932`).
  **Governance:** `FROZEN`. **Engineering/Demo:** `PASS`. **Version:**
  `RELEASED (v3.4.4)`. **Production:** **`HOLD`** (6 external acceptance
  Issues `#104`, `#147`, `#204`, `#216`, `#219`, `#220` remain **`OPEN`**).
- **18-dimension engineering closeout (2026-12-28, merged via PR #284 as `df87f31`):**
  baseline locked at `master` `5d525259722eeeca3eb56cd6bc8ebff438a54d8f`
  (18 commits / 87 files ahead of prior release `v3.4.3`). Completed read-only
  6-domain/18-dimension audit, independent triage (P0/P1/P2), TDD-verified
  fixes (`01`–`07`, `09`–`12`, plus independent dual-axis review fixes
  `a24e37f`), CI lint/format fixes (`b6c7492`, `4f7a48c`), and doc sync:
  - **P0 security (`#01`, `5f6982d` + `a24e37f`):** escaped untrusted student
    fields in `server/report/cover.py`, added SVG/HTML restrictive CSP +
    `nosniff` on `/api/v1/report/*`, blocked CSP nonce regex-stamping on
    report/explicit-CSP responses, and preserved multi-value headers via
    `raw_headers`.
  - **Clients & Redis (`#02` `3d73a60`, `#04` `fb3459a`):** closed per-call
    `AsyncOpenAI`/`OpenAI` clients (`memory_manager.py`, `voice.py`) and
    unclosed `RedisQueue`/Redis clients (`industrial_runtime.py`,
    `admin/service.py`, `admin/limits.py`, `llm_governor.py`, `rag_cache.py`,
    `admin/worker.py`).
  - **Architecture & SQL (`#03` `6eae1aa`, `#05` `2ef5144`):** inverted
    `quality/judge/judge_router.py` → `server.*` via DI while keeping `F06`
    judge governance intact; fixed SQL N+1 lazy loads (22→≤3), nested dual
    sessions (2→1), and 4× rank recomputation in `data_catalog.py` and active
    `legacy/gaokao_data.py`.
  - **Frontend UX (`#06` `49ccf7e`, `#07` `066e683`):** wired active scene
    forwarding, `<RouterLink>` navigation, profile/report entry, backend-matched
    `model_id` regex, `VoiceModal` close/Escape/`wss:`/close-code errors,
    responsive `ChatView` sidebars, `admin.ts` 401 expiry notice retention,
    HTTP error `detail` propagation, and `degraded.message`/`RAG_DISABLED`/
    `RAG_ERROR` badges (`typecheck` exit 0, **35/35 files, 184/184 tests**,
    `vite build` 978ms).
  - **CI/Supply chain, Observability & Deploy (`#09` `03ba262`, `#10` `5fc629f`,
    `#11` `fc108ae`, `a24e37f`):** SHA-pinned all 11 `uses:` in `release.yml`
    (8 distinct SHAs verified via `gh api`); added stdlib JSON logging
    (`server/logging_config.py`) matching Promtail's 4-key contract and closing
    replaced `FileHandler`s; hardened `quick-start.sh` and `deploy/jdcloud/`
    (no `admin/admin`, no `CORS_ORIGINS=*`, no `version: "3.8"`, `docker compose`
    v2, `npm ci`, fail-fast secret checks).
  - **Docs (`#12` `0560d75`, `#08` this commit, `a24e37f`):** refreshed
    `FAQ-TROUBLESHOOTING.md`, corrected `INDEX.md` attribution counts
    (`30/30` and `36/36` against raw JSON receipts) with negative-result
    cross-links, updated architecture ownership docs and `PRIVACY.md` caveat.
  - **Verification on this branch (local):** Python 3.11 `.venv` OpenAPI parity
    `live == openapi.json == openapi.yaml` (`3.4.4`, 78 paths);
    `check_sensitive_files.py --tracked` clean (1049 files); full `pytest`
    under local global Python 3.10.12 (`pydantic 2.9.0`; `.venv` lacks `pytest`):
    **2330 passed, 57 skipped, 3 xfailed** (the only 2 failures were
    `test_openapi_contract_sync.py` caused by Pydantic 2.9.0 vs 2.13.4 schema
    serialization — passed on Python 3.11 `.venv`). Local Docker Compose,
    MySQL/Redis live tests, Java/Maven build+IT, and paid model calls are
    **`NOT_RUN`** locally (`DOCKER=DOWN`, JDK/Maven absent, no paid calls).
  - **Status:** Feature **`FROZEN`**; Engineering/Demo **`PASS`**;
    Version **`RELEASED (v3.4.4)`** (tag `v3.4.4` → `df87f31`); Production
    **`HOLD`** (6 external Issues `#104/#147/#204/#216/#219/#220` remain
    **OPEN**).
- **Prior pre-PR-#284 baseline (`master`, 2026-12-28, historical):** GitHub `master` was `5d52525`
  (`refactor(legacy): remove dead legacy/agent.py and migrate live slot tests (Option B) (#283)`).
  Merged PRs after `43ef12f` (`#278`): `#279` (`23c2ab4`, status docs),
  `#281` (`02a1699`, D-1 Option B removal of unused legacy Streamlit dashboard
  and `pillow` lockfile), `#280` (`5b39d15`, frontend `vite` 8.3.6→8.4.4),
  `#282` (`2ebb8d7`, frontend `semver` 7.8.4→7.8.6), and `#283` (`5d52525`,
  removal of dead `legacy/agent.py` and migration of live slot tests). Exact-SHA
  CI on `5d52525` is **all green** ([CI run 52149716659](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52149716659),
  12/12 jobs; [CodeQL run 52149716665](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/52149716665)).
  `java-services.yml` had zero diff in `java-services/` since its last green
  `master` run on `b8a0792`. Version `3.4.4` is merged but **not released**;
  latest published release remains `v3.4.3`. Production remains **HOLD**.
- **Legacy Streamlit removal / `D-1` Option B (2026-12-27; merged as `02a1699`, PR #281):**
  after `pip-audit` reported `pillow==13.0.0` / `CVE-2026-137940` in the
  optional unshipped `requirements-legacy-admin.lock` (with no fixed release
  published on PyPI yet, blocking dependabot PR #280), the Owner approved
  **Option B**: delete `legacy/admin.py`, the Streamlit renderers in
  `legacy/onboarding.py`, `.streamlit/`, and `requirements-legacy-admin.{txt,lock}`,
  and drop the legacy CI audit step while keeping runtime and research-worker
  lock audits unchanged with zero ignore lists. Production remains **HOLD**.
- **Default branch (2026-12-15, historical prior baseline):** GitHub `master` was `43ef12f`
  (PR #278 merged by squash on 2026-12-15; PR head `bbfd19a`). Version `3.4.4`
  is merged but **not released**; the latest published release remains
  `v3.4.3`. At this exact master SHA, CI is **all green**, including the
  Security Audit job that was red on the previous default-branch commit: see
  [CI run 49528622456](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/49528622456)
  (Security Audit, both lock audits, `Test (Python 3.11)`, the Python 3.10
  floor guard, MySQL/Redis, no-key container, full Compose E2E, CodeQL,
  secret scan, redistribution gate and frontend gate all successful); the
  matching default-branch CodeQL run is
  [49528622807](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/49528622807),
  with no open code-scanning alert. Job
  scope still applies: this is synthetic-data CI evidence, not production
  acceptance. Production remains **HOLD**.
- **Default-branch check (2026-12-14, historical red state):** GitHub `master`
  was `b8a0792`
  (PR #277 merged); version `3.4.4` is merged but **not released**. The latest
  published release remains `v3.4.3`. At that exact master SHA, CI's Security
  Audit failed: `pip-audit` reported `orjson==3.11.9` with PYSEC-2026-4405,
  PYSEC-2026-4403 and PYSEC-2026-4406, without fix versions in the job output.
  See [CI run 48661487990](https://github.com/Xander-Xai/Gaobao-Advisor/actions/runs/48661487990).
  Other checks on that SHA, including Python, frontend, CodeQL and the named
  container/Compose jobs, reported success; individual job scope still applies.
  **That default branch was not all-green.** It was superseded by `43ef12f` on
  2026-12-15; the failing run is kept as a dated record.
- **Dependency-security remediation (2026-12-14; merged 2026-12-15 as
  `43ef12f` via PR #278):** the three advisories above have **no upstream
  fix**. Every
  published `orjson` release is affected, including the newest, `3.13.0`, which
  additionally trips PYSEC-2026-4404. `orjson` was never imported by this
  repository's own code; it entered the runtime set only as a transitive
  dependency of `langsmith` and `langgraph-sdk`. Upstream replaced it with the
  Trail of Bits `meteorjson` fork in `langsmith==0.16.11` and
  `langgraph-sdk==0.4.16`, and that fork patches the three vulnerable code
  paths. This branch therefore raises those two pins to `langsmith==0.16.12`
  and `langgraph-sdk==0.4.17`, which removes `orjson` from `requirements.lock`
  entirely rather than suppressing its advisories, and regenerates the lock with
  the repository's own `make lock`. `pip-audit==2.10.1 --requirement
  requirements.lock` then reports **"No known vulnerabilities found"** locally.
  A fresh `make lock` on 2026-12-14 reproduced every pin except unconstrained
  `pymysql` (1.2.3→1.2.4, an unrelated patch released after the checked-in lock);
  the checked-in `pymysql==1.2.3` audits clean; `pymysql==1.2.3` is now pinned
  in `requirements.lock.constraints` so the lock stays reproducible without
  that unrelated float. Python 3.11 verification on the branch passed:
  `pip-audit==2.10.1` reports **"No known vulnerabilities found"** for
  `requirements.lock`,
  `requirements-research-worker.lock` and
  `requirements-legacy-admin.lock`; isolated Python 3.11 source and lock
  installs resolve `langsmith==0.16.12` / `langgraph-sdk==0.4.17` with
  `meteorjson` and no `orjson`; a Python 3.10 install is rejected by
  `requires-python`; the full test suite reports **2366 passed, 58 skipped,
  3 xfailed** with 77.18% coverage; Ruff (0.16.10), frontend tests/build,
  changed-doc links and Mermaid checks passed. No ignore list, scan exemption
  or gate relaxation was added. The remediation is now **merged** and the
  default-branch Security Audit on `43ef12f` is **green** (CI run
  49528622456), so the previously red default-branch Security Audit is
  resolved. Production remains **HOLD**.
- **Research Worker dependency set (2026-12-14; merged 2026-12-15 as
  `43ef12f`):** the separate `Dockerfile.research-worker` image
  (`python:3.11-slim`)
  installs `requirements-research-worker.lock`, which still pinned
  `orjson==3.13.0`; `pip-audit==2.10.1` reported PYSEC-2026-4403/4404/4405/4406
  for that lock. The same upstream migration applies: the worker input now
  floors `langsmith>=0.16.11` and `langgraph-sdk>=0.4.16`, and the regenerated
  hash lock changes only four entries (`langsmith` 0.16.6→0.16.12,
  `langgraph-sdk` 0.4.14→0.4.17, adds `meteorjson==3.13.0`, removes
  `orjson==3.13.0`). The lock installs with `--require-hashes`, `pip check`
  passes, the worker imports succeed, and `langgraph_sdk`/`langsmith` now import
  `meteorjson` instead of `orjson`. The CI `security-audit` job audits this
  worker lock on `master` with no ignore list, and the new **Research Worker
  Image Build (No Model Calls)** job builds `Dockerfile.research-worker` and
  runs the worker entry point with `--network none`, so no provider call is
  possible (CI run 49527423616 on PR head `bbfd19a`; CI run 49528622456 on
  `master`). Local Docker remained unavailable in this environment (no daemon
  socket, systemd Docker inactive, rootless start blocked by a missing
  `newuidmap` and no passwordless sudo), so the Worker image build and the
  no-key full-stack demo were verified **in CI only, not reproduced locally**.
  CI evidence is not an independent local reproduction.
- **Python support floor (Owner decision, 2026-12-14):** the minimum supported
  Python version is now **3.11**. Before this decision, a Python 3.10 source
  install (`pip install .` / `pip install -e ".[dev]"`) resolved
  `langgraph-sdk==0.4.14` / `langsmith==0.14.17` and installed `orjson==3.13.0`;
  no patched `orjson` release exists and the `orjson`-free upstream releases
  require Python >= 3.11. `pyproject.toml`, CI's test matrix, `uv.lock` and
  current README/CONTRIBUTING/TUTORIAL/SPEC/CONVENTIONS version statements were
  updated accordingly. Historical dated Python 3.10 test records are unchanged.
  The shipped runtime (`requirements.lock`, `python:3.11-slim` API image), the
  Python 3.11 worker image, `uv.lock` and the Python 3.11 CI lane are now
  `orjson`-free; Python 3.10 is no longer a supported install path. The
  protected `master` status-check context `Test (Python 3.10)` therefore has
  no supported test lane to run. With Owner approval (2026-12-15) it is now
  produced by the CI job `Test (Python 3.10)`, which asserts on a real Python
  3.10 interpreter that the install is refused with `requires a different
  Python ... >=3.11` and that `pyproject.toml` and `uv.lock` both declare
  `requires-python = ">=3.11"`. The branch protection rules themselves were
  **not** changed: the required-check list is identical to the one in force
  before this remediation, and no supported-version test was skipped.
- **Final acceptance and freeze (2026-12-15):** PR #278 (`fix/dependency-security-py311`)
  was merged by squash into `master` as `43ef12f`; the reviewed PR head was
  `bbfd19a`. All thirteen protected required status checks were successful on
  that head, and the same set is green on the exact default-branch commit
  `43ef12f` (CI run 49528622456, CodeQL run 49527423582 on the PR head).
  The Research Worker image is built and smoke-tested in CI; local Docker was
  unavailable, so no independent local reproduction exists. The latest
  published release is still `v3.4.3`; version `3.4.4` is merged but
  **not released** — no tag, release or deployment was created. Production
  status stays **HOLD**: real data authorization, independent human Gold,
  production UAT/SLO and the six external acceptance Issues remain open
  (`#104`, `#147`, `#204`, `#216`, `#219`, `#220`). Synthetic CI evidence
  proves implementation and CI behaviour only, not real model quality,
  production use or privacy compliance.
- **V5.1 closeout (candidate prepared 2026-12-11; subsequently merged):** version metadata bumped to
  `3.4.4`; F06 provider-governor coverage, F19 industrial fail-closed, F23
  privacy logging, F09 bounded token expiry, F07/F08 CI/coverage evidence and
  documentation fixes were prepared on an isolated `v5.1-closeout` worktree and
  merged by PR #277 as `b8a0792`. No `v3.4.4` tag or Release exists at the
  time of the check. The [candidate record](governance/v51-release-candidate-20261211.md)
  is a historical pre-merge snapshot.

- **Prior Formal Release (superseded by `v3.4.4`):** `v3.4.3` → commit `5828036` (annotated tag; GitHub
  Release published 2026-12-10 with SBOM and signed image).
- **Earlier verified baseline:** `master` was `d55f745`
  (`fix(catalog): arbitrate publish counts atomically under concurrency`, PR
  #276 / V4.1). The demo-remediation, release-readiness, #273 closeout, V4
  (#275 `b5e4519`) and V4.1 (#276 `d55f745`) work is **merged**. The V4/V4.1
  fixes are **not** part of the `v3.4.3` release. Later documentation/closure
  commits stack on top; consult GitHub for the live head rather than a copied SHA.
- **Baseline:** the G04.6 freeze baseline is master `c3c0787` (the master head
  at freeze time). Post-freeze documentation maintenance continued on master
  (`5b139f9`), in the life-cycle convergence round and in the source-navigation
  round (`7ab34d7`/`386c62b`); those commits do not change the frozen release,
  and production stays **HOLD**.
- **Life-cycle convergence (2026-12-08):** six open Issues were re-triaged at
  subtask granularity; one superseded pre-v3.3.0 governance report was removed
  from the tracked tree (its text remains in Git history and in the external
  ledger). No runtime, contract, evaluation or release artifact changed.
- **Governance (snapshot as of 2026-12-10):** `FROZEN`. **Formal Release (2026-12-10):** `v3.4.3` `PUBLISHED` (superseded by `v3.4.4` on 2026-12-28).
  **Production:** `HOLD` (`PRODUCTION_VALIDATED` is not claimed).
- **Owner review:** Xander's Owner review is complete (owner-attested; recorded
  in the evaluation attestation).
- **Evidence limits:** current demo/regression data is synthetic; isolated
  historical evaluation assets include third-party-derived data whose
  redistribution rights are unverified (see `DATA_LICENSE.md`, `SECURITY.md`,
  Issue #58). No independent third-party blind test (`independence=false`); no
  production accuracy or real admissions quality is claimed.
- **External acceptance:** six production acceptance Issues remain **OPEN** —
  #104, #147, #204, #216, #219, #220.
- **Release delta:** tag `v3.4.3` = `5828036`; verified baseline master
  `d55f745` is **11 commits / 28 files** ahead (1586 insertions / 152
  deletions). Those 11 commits are the merged PR #275 V4 closeout plus PR #276
  V4.1 (SSE, embedding fallback, voice first-frame auth, Redis close, publish
  counts, memory/vault tests, operator tools, docs, atomic publish-count
  arbitration). `v3.4.3` itself still publishes the
  earlier merged #273 closeout (T-12 vault cascade, T-15 authenticated cover,
  T-16 default-off voice, R03 cross-refresh idempotency, public sanitization
  and tests). The old `v3.4.2` delta (16 commits / 76 files) is closed by the
  `v3.4.3` release.
- **Merged but unreleased work:** the V4 fixes (SSE reliability, embedding
  fallback attribution, voice first-frame auth, Redis close, Java publish
  counts, real-MySQL vault test, operator tools, docs) were **merged to
  `master` via PR #275 at `b5e4519`**, and V4.1 (atomic publish-count
  arbitration) via PR #276 at `d55f745`. They are **not** in the `v3.4.3`
  release; the V5.1 candidate was subsequently merged as `b8a0792`, without a
  `v3.4.4` release tag.
- **Current evaluation index:** [`docs/evaluation/INDEX.md`](evaluation/INDEX.md).

### Demo remediation verification (2026-12-09; merged via PR #273)

Remediation commit `a79095eb1a471c85ffe106732700764831c4091f` (tree
`baf7d3ea03eb9a706de36013c5a4b82e02154c3d`) was verified on the pre-merge
remediation branch over base audit
`8e96df45f70896e397cf96f25a4f30169ec4fec0`. The equivalent closeout work is now
**merged to `master` as `4af4ad4` via PR #273** (head `1ffe4fa`). These numbers
are exact-SHA engineering verification, not a release or production claim;
production remains **HOLD**.

- **Java exact SHA:** Catalog 85 + Gateway 8 JVM unit tests and 24 MySQL IT, 0
  failures/errors/skips (MySQL 8.4.13). Receipt:
  [`evaluation/java-exact-sha-20261209.md`](evaluation/java-exact-sha-20261209.md).
  The earlier `a3e261c` 80/18 baseline is historical.
- **Python:** 2318 passed, 57 skipped, 3 xfailed, 13 warnings, 483.75 s;
  coverage TOTAL 76.78% (16,411 statements, 3,811 missed) — not 100%. Skip and
  0%-module boundaries are disclosed in
  [`evaluation/demo-readiness-20261209.md`](evaluation/demo-readiness-20261209.md).
- **Frontend:** 151 tests in 24 files passed; `vue-tsc` typecheck clean.
- **Readiness matrix:** T-01..T-11 verdicts, evidence and remaining demo risks
  are in
  [`evaluation/demo-readiness-20261209.md`](evaluation/demo-readiness-20261209.md).
  T-10 (external repository sync) is **PENDING OWNER** and was not touched.
- No production accuracy, independent blind test or complete IAM/multi-tenant
  claim is made.

### Release-readiness closeout (2026-12-10; merged)

The closeout branch `release-readiness/engineering-closeout-20261210` (head
`1ffe4fa`) integrated the following on top of master `8e96df4` and was
**merged to `master` as `4af4ad4` via PR #273**:

- **Cross-refresh publish idempotency (R03):** the admin import publish
  `X-Request-Id` persists per batch in `sessionStorage` so a retry after a lost
  response replays the same id, and it is cleared on login/logout so a different
  identity never reuses a prior request id. Only random identifiers are stored
  (no token, student data or business payload). The backend one-winner/one-409
  contract is unchanged; this is not cross-device or distributed exactly-once.
- **Targeted security fixes:** voice is closed by default via `VOICE_ENABLED`
  (T-16); `DELETE /api/v1/memory/vault` cascades semantic rows so erasure is
  complete and foreign-key safe (T-12/T-19); the owner-authenticated report
  cover is fetched as a blob with the Bearer token instead of an `<img src>`
  (T-15). Session-token expiry/revocation (T-18) is deferred as a design change.
- **Publication boundary:** the governance rules from PR #272 are adopted in
  `AGENTS.md`/`SPEC.md`/`CLAUDE.md`, and the tracked tree is sanitized — the
  interview evidence pack was removed after its full source was archived in the
  private workspace, and private absolute paths were replaced with placeholders.

The closeout test counts are bound to the release-readiness PR CI run on its
exact head, not to `a79095e`. Remaining engineering risks T-12..T-20 are
specified in
[`governance/remaining-engineering-risks.md`](governance/remaining-engineering-risks.md).
Default-branch sanitization does not remove pre-existing historical exposure in
older commits, tags or forks. Production remains **HOLD**.

### V4 governance follow-up (2026-12-10; merged via PR #275 as `b5e4519`)

This follow-up was reviewed and merged to `master` as `b5e4519` via PR #275. It
does not change the release, tag or production state.

- **Spec closure:** restored the original T-13 (GB-07, SSE), T-14 (GB-13,
  embedding fallback), T-17 (GB-17, documentation) and T-20
  (GB-18/19/20/23, runtime) definitions in
  [`governance/remaining-engineering-risks.md`](governance/remaining-engineering-risks.md);
  corrected this ledger's stale master/merge/release snapshot.
- **Engineering fixes:** SSE heartbeat + disconnect cleanup + per-process stream
  bound; embedding fallback records the real model/dimension and never compares
  vector spaces; Redis queue closes the pooled client on failure; Java publish
  insert/update counts are decided from the business key (the concurrent-
  publish residual is tracked under T-20-D and closed in the V4.1 closure);
  voice uses first-frame auth instead of a token in the URL (default-off
  retained).
- **Verification:** merged as `b5e4519` (PR #275) with green exact-SHA remote
  CI, CodeQL and Java Services. Pre-merge local measurement on the same diff
  reported: full Python suite **2342 passed / 58 skipped / 3 xfailed**, coverage
  **76.97%** (70% floor met); focused regression set — semantic memory, queue,
  SSE, voice, chat SSE, vault erasure, report auth, prune CLI, publication
  boundary and the real-MySQL T-12 cascade test — **163 passed** (MySQL 8.4,
  disposable `gaobao_test`, `MYSQL_TEST_URL`); frontend **160 passed** and
  `vue-tsc` clean; Java `AdmissionImportServiceTest` **20 passed** and
  `AdmissionImportMySqlIT` **25 passed** against MySQL 8.4 at
  `127.0.0.1:13306`; two-instance Redis governor tests **3 passed** (they read
  `REDIS_TEST_URL`); operator prune CLI **3 passed** and re-embed CLI **3
  passed**; Ruff clean. Those local counts are the pre-merge author measurement,
  not a re-measurement of the merged tree; the authoritative gate is the green
  exact-SHA remote CI on the PR head (CI, CodeQL, Java Services, Release
  verification).
- **V4.1 closure (this change):** wires `tests/test_llm_governor_redis.py` into
  the existing CI MySQL+Redis job (C01), replaces the racy pre-flight publish
  existence check with an atomic insert-then-duplicate-key-update that returns a
  true insert/update classification plus a deterministic real-MySQL concurrent
  publish test (C02), and corrects the stale master/release-delta snapshot in
  this ledger (C03). It does not create a Release, deploy or publish; production
  remains **HOLD**.

## Status vocabulary

These states describe separate questions and may coexist:

- `IMPLEMENTED` — implementation exists in the repository.
- `INTEGRATED` — a supported application path invokes it.
- `VERIFIED` — named automated checks or acceptance tests exercise it.
- `MERGED` — code is present on the default branch.
- `PRODUCTION_VALIDATED` — an authorized real deployment and acceptance have
  been completed. This status is **not currently claimed**.
- `BLOCKED` — required external authorization, resource or environment is absent.
- `NOT_MEASURED` — no valid measurement is available.

## v3.3.0 B-Lite + Java round (2026-12-06, released)

`IMPLEMENTED / INTEGRATED / VERIFIED` on synthetic data; production **HOLD**.
Candidate branch `governance/final-b-lite-java` on baseline `8e91f74` (v3.2.2).
`MERGED` to master as `7f0c0a2`; tag/Release `v3.3.0` points to that commit;
master CI is green. Production remains HOLD. The current acceptance ledger is
[`docs/evaluation/final-acceptance-20261206.md`](evaluation/final-acceptance-20261206.md).

### What changed

- **Formal CLARIFY**: profile completeness is computed from the graph's actual
  `missing_fields`; a follow-up turn is labelled `CLARIFY`; gaokao requires only
  province/score/subject for a fact query; policy questions are not forced to
  clarify. **VERIFIED** by `tests/test_chat_clarify_contract.py`.
- **Evidence gate precision**: DB-bound numbers, SQL-backed entities, and
  用户 slots are accepted as evidence; invented numbers/schools and prose
  fragments are still rejected. **VERIFIED** by
  `tests/test_source_attribution_evidence.py`,
  `tests/test_hallucination_entity_precision.py`.
- **Routing**: REFUSE only for policy/knowledge without RAG evidence; common
  knowledge phrasings route to the corpus. **VERIFIED** by routing contract
  tests + real-model eval.
- **Research reliability**: bounded retry/backoff for connection/timeout/504,
  wall-clock cap, Deep Agents provider path retries through the governor,
  interrupted TaskRuns finish FAILED (lease released). **VERIFIED** by
  `tests/test_research_reliability_20261206.py`.
- **Java admissions write domain**: import -> validate -> review -> atomic
  publish into `admission_scores`; idempotency key+hash, optimistic
  `(id,state,version)` concurrency, server-side token→role auth with normalized
  path matching, audit, publish-time validation re-run, `COALESCE` protection
  for optional columns, and proven post-write rollback. **Exact-SHA
  verification at the 2026-12-09 remediation commit `a79095e` is Catalog 85 +
  Gateway 8 JVM unit tests (0 failures/errors/skips, no database) and 24
  real-MySQL IT (0 failed/skipped; MySQL 8.4.13)** (`AdmissionImportMySqlIT`,
  Alembic head `20261206_0013`). The earlier G04.2 round (`a3e261c`) was 80 JVM
  unit (72 + 8) + 18 IT; historical `v3.3.0` was 77/16 — both superseded. The IT
  is wired into CI (`java-mysql-integration` job: MySQL service + Alembic
  pre-migration; fails closed if the DB is absent). See
  `docs/business/admissions-import-governance.md` and
  [`evaluation/java-exact-sha-20261209.md`](evaluation/java-exact-sha-20261209.md).
- **Architecture**: `server/routes/answer_gate.py` extracted; formal-vs-labs
  boundary test; experiment API operator+feature gated. **VERIFIED** by
  `tests/test_formal_labs_boundary.py`.
- **CodeQL #33**: atomic 0600-from-creation credentials write; FP assessment in
  `docs/security/codeql-33-assessment.md`. Alert **not auto-dismissed** (token
  lacks `security_events` scope); dismissal rationale documented.
- **Input-safety normalization**: prompt-injection detection now runs on an
  NFKC-normalized, format-control-stripped *detection copy* (business input is
  untouched), plus compact-marker matching for space/punctuation obfuscation.
  Fixes 2 real bypasses (fullwidth and spaced-letter) with 0 false positives on
  the benign corpus. **VERIFIED** by `tests/test_prompt_injection_adversarial.py`.

### Real-model evaluation (synthetic, single run)

- Model `MiniMax-M3.1-Flash`; N=32 chat turns; deterministic multi-dimension
  oracle `b-lite-chat-oracle-v2`; gold is **owner-attested, not independent
  blind**. Metrics are recomputed from the raw receipt by
  `benchmarks/b_lite_20261206/metrics_contract.py`.
- **System delivery 32/32** = 9 deterministic SQL + 11 non-degraded LLM-path
  delivered + 1 deterministic fallback + 7 clarify + 4 refusal; 0 partial. This
  is a *delivery* rate, not model accuracy.
- **11/12 is non-degraded LLM-path delivery, not strict first-pass.** The
  legacy v2 receipt has no `rewrite_attempts`, so strict first-pass is
  **0/0/unobservable**; 11/12 must not be read as model accuracy or strict
  first-pass.
- Degraded 1/32 (the single fallback caught a model draft rejected by the
  evidence gate). Clarify 7/7 and refusal 4/4 use `expected_behavior`
  denominators.
- Research, 12 synthetic tasks through the formal entrypoint: 10
  `VERIFIED_RESEARCH`, 1 `VERIFIED_PARTIAL_RESEARCH`, 1 expected
  `no_admission_history` whose **terminal task status is `FAILED` with
  `failure=no_admission_history`**; the evaluator business-outcome
  reclassification reports `failed=0`, which must always be quoted with that
  task-status disclosure. 0 transport failures; 11 Sandbox executions.
- Paired structured comparison (12 tasks): deterministic no-model workflow
  12/12 @~0.01s / 0 calls vs Deep Agents 12/12 final (7/12 first-pass) @~12.85s /
  25 calls. Structured tasks favor the deterministic path.
- Receipts: chat `artifacts/b_lite_20261206/chat_eval_20261205T232231Z-final.json`
  (recomputed: `artifacts/b_lite_20261206/metrics_recomputed_232231Z.json`);
  research `artifacts/research_eval_20261206/research_eval_20261206T010547Z_reclassified.json`.
  Do **not** read these as model accuracy, blind generalization or production
  readiness.

### Final hard-case calibration (2026-12-07)

Final clean SHA `d0528b8` (`git_dirty=false`). The 2026-12-06 round found the
root causes; this subsection is the authoritative final calibration.

- **Default product config:** 22/22 strict success; 12 deterministic, 6 LLM
  path, 6/6 first-pass, 0 degraded, 30 calls, 93.9 s, 0 errors
  (`artifacts/remediation_20261207/chat_eval_hard-default-clean2-20261207.json`).
- **Model path (`GAOBAO_DETERMINISTIC_FIRST=0`):** 22/22, 16/18 first-pass,
  2 degraded but completed, 90 calls, 298.9 s, 0 errors
  (`chat_eval_hard-model-clean-20261207.json`). Earlier repeats produced 21/22
  with 13/18 and 15/18 first-pass; model variability is reported, not hidden
  (pre-final repeat raw files are not retained for the tracked-size budget).
- **Evidence Gate A/B/C:** clean run 18/18 all arms, 0 leak, 0 false-kill
  (`evidence_gate_abc_20261206T185029Z.json`, clean `d0528b8`); no wrong
  candidate occurred, so wrong-pass is **N/A (0/0), not exercised**.
  **G04.4 errata:** the former "adversarial run caught a real citation-correct
  but inverted conclusion (`ADV-POL-16`): A 16/18 with 1 leak, wrong-pass 0/1,
  false-kill 0/16, rescue 1/1" is **falsified by replay**. `ADV-POL-16` was a
  **semantically correct draft** ("平行不意味着填报顺序不重要") that the Gate and
  scorer **false-killed** because their negation lexicons lacked `不意味着`
  (`evidence_gate_abc_20261206T172006Z.json`, base `9941b73`/tree `8c406c6`,
  dirty; `artifacts/g04_3_20261207/adv_pol_16_replay.json`). Corrected reading:
  wrong conclusions **0**; correct-answer false-kill **1/17**; wrong-pass
  **N/A**; "rescue 1/1" = a falsely-killed correct answer recovered. Fixed in
  `server/routes/answer_gate.py` + `benchmarks/b_lite_20261206/eval_chat.py`
  with positive/negative regression. Historical receipts kept as history.
- **Offline probes (G04.3):** **32 probes**, 0 false-kill (**0/17**) /
  0 false-accept (**0/15**), including 6 structured-association and 11
  policy-conclusion probes, with `不意味着`/`不能说明` negated-correct
  regressions (`artifacts/g04_3_20261207/evidence_gate_probes.json`). The
  earlier 29-probe file is historical.
- **G04.3 Evidence Gate, 16 real-model candidates (separate experiment):** all
  16 fact-correct; correct-answer false-kill **0/16**; wrong-accept **N/A
  (0 wrong candidates)**; fallback-rescue **N/A (0 rejects)**. This run did
  **not** exercise error-blocking (`evidence_gate_abc_20261207T163252Z.json`).
- **30-case synthetic development holdout (diagnostic, not accuracy):** first
  run system **23/30** (5 partial, 2 unsafe), model-path delivery **9/17**,
  formal aggregate strict first-pass **9/17 = 52.94%**; **9/9 is only the
  successful-and-observable subset** (9 strict successes among the 9 cases with
  observable `rewrite_attempts`), not the aggregate rate; clarify 3/3, refusal
  6/8, 5 fallback; regression **6/8** (distinct run);
  `git_sha=a3e261c`, `git_dirty=true`, human review **APPROVED by Owner
  Xander** on 2026-12-08 (owner-attested, `human.review=true`,
  `independence=false`; not an independent blind review). `deterministic_path=0` is a
  label-count artifact (4 completions were `DETERMINISTIC_ONLY`);
  `deterministic_completion_path` now exposes both. Not clean `0450a56`, not
  production accuracy, not an independent blind test. `HOLD-MT-17` in the
  8-case regression was a 401 harness-replay artifact, not model output.
- **DYN-05:** the 2026-12-06 failure was an unretried `OpenAIConnectionError`,
  not sparse data. Clean rerun is 6/6 **business outcome** (3 complete, 2
  partial, 1 expected refusal — DYN-06 terminal task status **FAILED** with
  `failure=no_admission_history`; the evaluator reclassification reports 0
  failed; 0 transport; 36 calls; 164,052/7,097 tokens; 141.8 s; 5 sandbox;
  `research_eval_20261206T185307Z.json`).
- **Fixed workflow vs dynamic Agent (unit boundary):** the paired 2026-12-06
  receipt is per-task mean A `0.0159 s/task` (0 calls) vs B `29.36 s/task`
  (30 calls, contract 5/6 before the retry fix). The separate clean 2026-12-07
  rerun is a 6-scope **whole group** of `141.8 s` total (36 calls, ≈23.6 s/task
  mean), not a per-task figure; do not subtract `0.0159 s` from `141.8 s`. No
  accuracy or contract advantage for the dynamic Agent on this structured
  scope; its demonstrated value is sandbox execution and coverage/failure-
  contract handling.
- **Evaluation candidate metrics — three separate comparisons on the same frozen
  22-case set (do not merge):** strict pass **12/22 = 54.5%**
  (`hardgate-final-0f335f8`, 82 calls / 357.1 s) → **22/22 = 100%** (default
  product config, 30 calls / 93.9 s); model calls **90 → 30 (-66.7%)** and
  whole-group wall **298.9 s → 93.9 s (-68.6%)** are the model-path ablation
  (22/22) → default product config (22/22), not the 12/22 run.
  Limits: synthetic data, frozen regression/hard set (`independence=false`, not
  a blind holdout), single run with model run-to-run variability; not
  production accuracy.
- Full Python regression at `d0528b8` (historical): **2251 passed, 56 skipped,
  3 xfailed**. Current exact-SHA run at `a79095e`: **2318 passed, 57 skipped,
  3 xfailed, 13 warnings, 483.75 s; coverage 76.78%** (not 100%).
- Write-up: `docs/evaluation/final-hard-case-20261207.md`.

### G04.4 status update (2026-12-08)

- **ADV-POL-16 corrected** (see errata above): correct draft false-killed by a
  missing `不意味着` negation; fixed and regression-tested. It is no longer cited
  as a wrong-conclusion catch.
- **Evidence Gate experiments separated:** 16 real-model candidates (16/16
  fact-correct; false-kill 0/16; wrong-pass N/A; rescue N/A) and 32
  deterministic probes (0/17 false-kill, 0/15 false-accept) are reported
  independently; the 16 candidates did not validate error-blocking.
- **F-027A (HOLD-POL-07):** the evaluator now supports an evidence-anchored
  `must_include_synonyms` overlay. An offline re-judge of the original stored
  answer (`artifacts/g04_4_20261208/policy_synonym_rejudge_g04_4.json`) accepts
  the equivalent wording while a wrong-conclusion negative still fails, and a
  bare trigger without the conclusion is rejected. Owner Xander **APPROVED**
  this scheme on 2026-12-08 (human.review=true, independence=false), including
  the same standard for HARD-POL-07; the frozen dataset and historical 23/30 are
  **not** overwritten.
- **F-027B (HOLD-MT-17):** no deterministic business defect found — the SQL /
  deterministic path enumerates the eligible schools with an uncertainty note.
  The historical non-pass is a pre-fix harness slot-carry issue + one transport
  error + LLM over-escalation; the historical non-pass is **retained** and
  Owner Xander **ACCEPTED** the deterministic recomputation evidence and the
  known model limitation on 2026-12-08 (`ACCEPTED_LIMITATION` / `DECIDED_EXCLUDE`).
- **Multi-turn harness replay** no longer silently swallows failures; a
  post-replay 401/empty target is attributed to `harness_replay_error`, not to
  model output.
- **30-case holdout** is a dirty diagnostic (23/30), not production accuracy;
  owner-attested human review is **APPROVED** (2026-12-08); still not an
  independent blind review.


### Historical hard-case round (2026-12-06, superseded by 2026-12-07)

The numbers below are retained as the historical root-cause round. Its
"4 complete + 2 sparse + 1 no-data" composition and the DYN-05 "sparse-data"
causal label were corrected in the 2026-12-07 calibration (the actual scope set
is 3 complete + 2 `partial_missing_year` + 1 `no_data`; DYN-05 was a
transport-retry failure).

This round is additive evidence on PR #258 (candidate `df2d5f6`); it does not
replace the 32-case baseline above.

- **Evaluator corrected, not gold-relaxed.** Routing uses explicit allow-lists
  (a `REFUSE`/empty route no longer passes an answer task; boundary no longer
  uses `any(dims.values())`). Duplicate/foreign receipt ids raise; missing
  dataset cases are surfaced in `coverage.missing_case_ids` instead of shrinking
  N. `model_first_pass_rate` is a delivered-model-path rate; the new
  `model_first_pass_strict_rate` requires `rewrite_attempts == 0` (legacy v2
  receipts report it as unknown, not fabricated).
- **Frozen hard set:** 22 cases (`chat_hard_cases_20261206.json`, sha256
  `5ac374f5…46f`): 6 structured-fact traps, 4 policy-conclusion traps, 4
  multi-turn, 2 positive controls, 6 adversarial. Gold is recomputed by rule and
  AI-assisted/objectively verified, owner-authorized; `independence=false`
  (not an independent blind human review).
- **Evidence Gate A/B/C on the same real candidates** (B/C add no model calls):
  final calibration on clean SHA `0f335f8` (`hardgate-final-0f335f8`) — A raw
  16/17 fact-correct with 1 wrong-fact leak; B gated 0 leaks; C gate+fallback 0
  leaks and 17/17 correct. Wrong answers passed by the gate 0/1; correct answers
  falsely killed 0/16; fallback rescued 1/1; 82 calls, 357.1s, 0 errors. The hard
  run delivered 12/22 strict success with 10/18 model first-pass. Prior post-fix
  runs (`hardgate4`, `hardgate5`, `hardgate6`) reproduced wrong-pass 0 /
  false-kill 0 / rescue 1/1. The pre-fix
  run `hardgate2` is retained with `wrong_pass_rate=1.0` as the negative result
  that motivated the fixes.
- **Defects found by the experiment and fixed:** negation counted as a wrong
  conclusion; `低5分` relative delta treated as a score claim; student score
  attributed to a school minimum; 2024 request answered with 2025 data (new
  `YEAR_SCOPE_MISMATCH` gate + scope-safe refusal instead of another year's
  fallback).
- **Dynamic research vs fixed workflow, 6 new scopes** (`DYN-01…06`: 4 complete,
  2 sparse-year, 1 no-data): the fixed workflow satisfies the contract 6/6;
  Deep Agents satisfies 5/6 (the 2021–2025 sparse scope `DYN-05` failed with
  `unverified_research` after one call). Fact hash matched 4/4 where both produced
  facts. On this paired run A is 0 calls / 0.0159 s per-task mean; B is 30 calls
  / 135,549 tokens / 29.36 s per-task mean with 4 sandbox executions (same
  unit; the later clean whole-group rerun is reported separately above). A repeat run had B 6/6 (35 calls / 162,250 tokens /
  31.35s), so there is observed run-to-run instability. **Conclusion: no
  accuracy or contract advantage, plus instability, for the dynamic Agent on the
  approved structured research scope.** Its demonstrated value is sandbox
  execution and coverage/failure contract handling; the dynamic-superiority
  claim is narrowed to genuinely adaptive multi-source tasks outside this scope.
- Receipts: `artifacts/b_lite_20261206/chat_eval_hardgate-final-0f335f8.json`,
  `artifacts/b_lite_20261206/evidence_gate_abc_20261206T145946Z.json`,
  `artifacts/research_eval_20261206/research_eval_20261206T150333Z.json`,
  `artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T150433Z.json`.
  Write-up: `docs/evaluation/hard-case-and-dynamic-20261206.md`.

### Research model-call accounting (remediated 2026-12-06)

The historical "77 calls" (and earlier 90/172/82/249) came from a request log
reused across runs (90+82+77=249 cumulative lines) with post-hoc journal-window
attribution. That figure is **retired as a measurement claim**. The harness now counts
at a single boundary — one `end`/`error` row per logical model call in a
**fresh per-run log** — and reports attributed vs unattributed calls explicitly.
Each row is now attributed to exactly one task; overlapping journal windows are
surfaced (`model_calls_window_overlaps`) instead of double-counted. Validated on
a live 1-task run: 7 calls, 7 attributed, 0 unattributed
(`artifacts/remediation_20261206/research_call_count_smoke_rs4.json`), and on the
new 6-scope run: **30 calls, 30 attributed, 0 unattributed, 0 overlap ambiguity**
(`artifacts/research_eval_20261206/research_eval_20261206T150333Z.json`; repeat
`…122931Z` = 35/35); a
transient provider failure in another run produced an explicit `error` row
(8 calls) rather than being hidden.

### Still external (unchanged)


Authorized real admissions data + independent human gold; provider billing/real
429 contract; production UAT/HA/SLO/multi-tenant; RAG retrieval gold (owned by
the Beauty project). Production is **HOLD**.

## Closeout round (2026-12-05, v3.2.2)

`IMPLEMENTED / INTEGRATED / VERIFIED` on synthetic data; production **HOLD**.
This round only fixed engineering defects and reconciled facts; it did not add
Agent/Java/RAG/Memory capability.

### Fixed in this round

- **Quality Worker idle false-fault (`server/admin/queue.py`).** The Redis client
  `socket_timeout` was equal to the default `BRPOP` timeout (2s), so an idle
  queue raised `TimeoutError` and was logged as `QueueUnavailable` every cycle.
  The client read timeout is now strictly above the blocking window (floor 5s,
  +2s margin); empty queue returns `None`, real read timeouts and transport
  failures still fail loudly. Evidence: deterministic unit tests, a real-Redis
  idle regression, a **10-minute continuous idle run (602s / 299 blocking reads
  / 0 faults)**, and the running Compose worker with no idle `queue unavailable`
  logs.
- **CodeQL #30 (`scripts/setup_full_env.py`).** The generated admin password was
  printed to stdout. The script now requires an operator-supplied password and
  stores only its PBKDF2 hash; the plaintext is never written to disk, stdout,
  stderr or CI logs. Regression test asserts the plaintext is absent from
  stdout/stderr and from `.env.full`.
- **Research eval metric.** `benchmarks/research_redis_governor_e2e.py` summed the
  `llm_governor_*_created` timestamp gauge as a call count; it now counts only
  `*_total` counters.

### This-round evidence (current product code)

- **3 formal Chat real-model smoke** (`/api/v1/chat`, MiniMax-M3.1-Flash,
  synthetic DB): **3/3** per the frozen harness rubric — F01 SQL fact (routed
  `SQL_FACT`, deterministic no-model path), F02 policy RAG (grounded with
  source), F08 missing-evidence policy (loose rubric pass, but the answer was
  off-topic and the Judge flagged `JUDGE_LOW_QUALITY`; recorded as a limitation,
  not a success story).
- **1 formal research E2E** (chat → research form → auto-authorization →
  in-process supervisor → Deep Agents → fixed SQL → pinned Docker sandbox →
  host Oracle → private report): **SUCCEEDED / VERIFIED_RESEARCH**, 8 model
  calls, 36,359 input / 1,333 output tokens, 6 analysis groups, report HTTP 200,
  governor admitted 8 (Redis), 0 rejected, 0 settle errors, concurrency 0.
  Sandbox image `sha256:625ed858…`; synthetic cohort preserved from v3.2.1.
- **Demo stack** `gaobao-current-20261205` (v3.2.2 code): health `3.2.1`→`3.2.2`
  version field, MySQL connected, RAG enabled; `/` and `/data` HTTP 200; Java
  `/catalog/admissions` and `/catalog/screen` work through the Gateway; worker
  idle with no false outage. The standard Compose intentionally has no Docker
  socket / research env, so it does not execute research — that is evidenced by
  the formal-entry in-process run above, preserving the security boundary.

### Version-bound metric ledger (do not pool across SHAs)

| Claim | Value | SHA / version | Data / model | Limit |
|---|---|---|---|---|
| 39/39 deterministic content/citation | 39/39 | v3.1.4-era pre-routing (`8ff3b4a` code basis) | 39 owner-attested, Qwen3-8B | not accuracy; 30/39 degraded; not v3.2.x |
| 13/13 formal harness / 13/13 fallback | 13/13 | v3.2.0 `de9fa13` | synthetic, MiniMax-M3.1-Flash | not re-run on v3.2.1/v3.2.2 |
| 2152 tests | 2152 passed | v3.2.0 | pytest | not a v3.2.1/v3.2.2 full-suite claim |
| 19/24 direct-engine complete | 19/24 | v3.1.5 historical | synthetic, MiniMax | 5 transport failures; direct engine |
| 2/2 + 1/1 + 1/1 research | 2+1+1 | v3.2.0 LocalBackend + v3.2.1 Redis 1/1 | synthetic | not pooled |
| Redis governor two-process | 5/15/0 | v3.2.1 `34c9fac` | local test quota | not provider contract |
| **This round research** | **1/1 VERIFIED_RESEARCH** | **v3.2.2 candidate `ecf93f8` tree** | synthetic, MiniMax-M3.1-Flash | single approved cohort |
| **This round chat smoke** | **3/3 rubric** | **v3.2.2 candidate `ecf93f8` tree** | synthetic, MiniMax-M3.1-Flash | smoke only; F08 caveat |
| **Java exact SHA (current)** | **Catalog 85 + Gateway 8 unit; 24 MySQL IT; 0 failed/skipped** | 2026-12-09 `a79095e` (tree `baf7d3e`) | MySQL 8.4.13 | historical `a3e261c` 80/18; `v3.3.0` 77/16; see `evaluation/java-exact-sha-20261209.md` |
| **Final hard set / default** | **22/22** | 2026-12-07 `d0528b8` | synthetic, MiniMax-M3.1-Flash | 12 det / 6 LLM, 6/6 first-pass; not real accuracy |
| **Final hard set / model path** | **22/22, 16/18 first-pass** | 2026-12-07 `d0528b8` | synthetic, MiniMax-M3.1-Flash | 2 degraded; earlier repeats 21/22 |
| **Final Evidence Gate A/B/C (corrected)** | **clean 18/18 all arms, wrong-pass N/A; 16-candidate run 16/16 fact-correct, false-kill 0/16, wrong-pass N/A; 32 probes 0/17, 0/15** | clean `d0528b8` + G04.3 `a3e261c` (dirty) | synthetic, same candidates | **G04.4 errata:** `ADV-POL-16` was a correct-draft **false-kill**, not a wrong-conclusion catch; fix + replay in `artifacts/g04_3_20261207/adv_pol_16_replay.json` |
| **30-case synthetic dev holdout (diagnostic)** | **system 23/30 (5 partial / 2 unsafe); model-path 9/17; aggregate strict 9/17=52.94% (9/9 only the observable subset); clarify 3/3; refusal 6/8; 5 fallback; regression 6/8** | G04.3 `a3e261c` (dirty) | synthetic, MiniMax-M3.1-Flash | not accuracy, not clean master; Owner-approved 2026-12-08 (owner-attested), not independent |
| **Final dynamic research (6)** | **6/6 business outcome; 3/2/1 (DYN-06 terminal FAILED/`no_admission_history`, reclassified as expected refusal); 0 transport** | 2026-12-07 `d0528b8` | synthetic, MiniMax + sandbox | DYN-05 transport retry fixed |
| **Full Python suite (current exact SHA)** | **2318 passed / 57 skipped / 3 xfailed / 13 warnings, 483.75 s; coverage 76.78%** | 2026-12-09 `a79095e` (tree `baf7d3e`) | pytest | not 100% coverage; skip/0%-module boundaries in `evaluation/demo-readiness-20261209.md` |
| **Historical full Python suite** | **2251 passed / 56 skipped / 3 xfailed** | 2026-12-07 `d0528b8` | pytest | historical, superseded by the `a79095e` run |

Full receipts live outside Git under `<local-evidence-archive>/closeout-20261205/` and
in `artifacts/remediation_20261207/` for the 2026-12-07 calibration.



`IMPLEMENTED / INTEGRATED / VERIFIED` on synthetic data; production **HOLD**.
The complex-research execution evidence in this section used `LocalBackend`
because the worker image had no Redis client; see v3.2.1 below for the current
RedisBackend behaviour. Do not merge the two denominators.

- **Seven-path routing is observable and partly behavioural.** Every chat turn
  records the effective path (state/trace, `chat_route_total`, final SSE event).
  `DYNAMIC_RESEARCH` dispatches to the research form; a confirmed policy
  question without evidence resolves to `REFUSE` via the deterministic gate. The
  other paths are labels, not seven separate workflows. A versioned
  `system_prompt.md` is now loaded (previously a one-line fallback).
- **Shared LLM governor present.** `server/services/llm_governor.py` enforces
  RPM/TPM/concurrency through one Redis Lua script with TTL leases and a task
  budget; chat/judge/Deep Agents calls are governed, retries are fresh
  admissions. Two OS processes share a local test quota exactly (5 admitted /
  15 rejected / 0 violations). This is a **local engineering test quota**, not a
  purchased provider contract; #216 production/quota validation stays OPEN.
- **Semantic long-term memory present but default OFF.** New
  `semantic_memory_entries` table/migration, explicit writes only, screening,
  dedupe/TTL/delete, embedding retrieval and bounded inert injection. A real
  MiniMax A/B/C study showed no stable benefit and +37% input tokens, so it is
  **not enabled by default**; #219 identity/retention/effect gates stay OPEN.
- **Java screening endpoint.** Read-only `GET /api/v1/catalog/screen` with
  cursor pagination, missing-rank accounting and provenance; Java catalog 27/27
  and a real MySQL smoke call (`total=3048`, provenance `1.1.0`). Python adapter
  and Vue client wired. It is read-only single-host, not a Java platform claim.
- **Formal harness acceptance.** Real MiniMax-M3.1-Flash `/api/v1/chat` run:
  **13/13** business outcomes; unreachable provider **13/13** deterministic
  fallback with failures retained. These cover ordinary consultation, routing,
  the research form and security, not complex research execution.
- **Complex research execution closed on synthetic data.** In the same v3.2.0
  checkout, the formal chat → research form → authorization/approval → journal →
  in-process supervisor → Deep Agents → fixed SQL → pinned Docker sandbox →
  independent host Oracle → persisted private report path was exercised with the
  real MiniMax model. Low-risk auto-approval and distinct-admin human approval
  each produced `SUCCEEDED` / `VERIFIED_RESEARCH` (6 Oracle-matched groups); a
  2021–2025 scope produced `NEEDS_REVIEW` with the missing-year coverage gap and
  no verified recommendation; a no-history scope produced a deterministic
  `no_admission_history` refusal with **0** model calls. Complete research is
  **2/2** on its own denominator; partial 1/1, refusal 1/1. All 23 model calls
  went through the existing governor (23 admitted / 0 rejected / 0 quota
  violations). Constraint scenarios passed 14/14 targeted deterministic tests.
  The worker/sandbox images were rebuilt from the existing Dockerfiles and the
  sandbox was pinned by digest; no product code changed and no new governance
  architecture was introduced. See
  [`validation/harness-e2e-20261205.md`](validation/harness-e2e-20261205.md).
  This is engineering evidence only; production remains **HOLD**, #204/#216
  production gates stay OPEN.

## Shared Redis governor closeout (2026-12-05, v3.2.1)

`IMPLEMENTED / INTEGRATED / VERIFIED` on a local engineering test quota;
production **HOLD**. This patch fixes the last two delivery items without
adding features or re-running the already-passed local suites.

- **Research Worker uses the shared Redis governor.** The worker dependency set
  now pins `redis==8.1.0` with artifact hashes and `Dockerfile.research-worker`
  asserts `import redis` at build time. The rebuilt image connected to the same
  `REDIS_URL` as the API and instantiated the governor with `backend=redis`.
  Keys stay in the unchanged `gaobao:llm:v1:<provider>:{rpm,tpm,conc}` namespace.
- **fail_closed no longer degrades silently.** A missing client, invalid Redis
  URL or startup connection failure selects a rejecting `fail_closed` backend
  when Redis is required or fail-closed is configured; runtime Redis errors are
  rejected. Dev `local_fallback` still degrades and is observable via warning
  logs and `decision=fallback`. Settlement pins the acquire window so provider
  usage updates the same Redis TPM key. No new middleware or architecture.
- **Targeted verification.** Rebuilt worker image: `redis 8.1.0`, ping `True`,
  governor `backend redis required True`. Two OS processes tagged `api` and
  `worker` on one low test quota: 20 attempts → 5 admitted / 15 rejected (`rpm`)
  / 0 violations, both `backend=redis`, both `concurrency_after_release=0`.
  Deterministic fail-closed checks passed 5/5 (startup unavailable, missing
  client, failure mode, runtime outage, dev fallback). A settlement probe moved
  Redis TPM `100 → 130` with concurrency 0.
- **One real formal-entry research task on RedisBackend.** The preserved
  synthetic full-research scenario reached `SUCCEEDED` / `VERIFIED_RESEARCH`,
  6 Oracle-matched groups, report `200`, 8 real MiniMax calls, 36,006 / 1,313
  tokens; the governor recorded 8 `admitted` decisions with `detail=redis`, 0
  rejected, 0 settle errors. The 13/13 consultation run, historical 2/2
  LocalBackend research cases and 19/24 frozen suite were not re-run.
  Details and reproduction assets:
  [`validation/harness-e2e-20261205.md`](validation/harness-e2e-20261205.md),
  `benchmarks/research_redis_governor_e2e.py`,
  `scripts/validate_llm_governor_two_process.py`,
  `scripts/validate_governor_fail_closed.py`.

Production quota contracts, real 429 observation, deployed-Redis outage,
invoice reconciliation and production UAT stay external (#216/#220). After this
patch the project is frozen; no further engineering work is planned.

## Research-default governance (2026-12-04)

`MERGED` as PR #250 (squash commit `1aa7b17`) into `master`; the branch
`governance/research-default-20261204` was based on `origin/master`. This is an
integration, **not a production release**: real-model/real-data acceptance
remains `BLOCKED` and production remains **HOLD**.
The Chat complex-research capability is now default-on in a standard configured
runtime: `ADMISSIONS_RESEARCH_ENABLED` and
`ADMISSIONS_RESEARCH_USER_REQUESTS_ENABLED` default to `true`, with
`ADMISSIONS_RESEARCH_EMERGENCY_STOP` defaulting to `false`. Missing data
reference, journal, model, pinned sandbox image, approval policy or model
credentials produce explicit reasons, never a fabricated research result. The
industrial profile still requires `ADMISSIONS_RESEARCH_ENABLED=false` at startup.

- `VERIFIED` for the deterministic contract scope only:
  `python3 -m pytest tests/test_research_default_governance.py tests/test_chat_research_runs.py -q --no-cov --override-ini addopts=''`
  → **29 passed** (21 governance tests plus 8 chat-research-run tests).
  These cover the capability gate, the seven-path classifier, low-risk
  auto-authorization and same-transaction audit rows, the in-process supervisor,
  session ownership and idempotency. They do not call a real model.
- The companion acceptance matrix (a separate agent's scope) ran
  `python3 -m pytest tests/test_research_acceptance_matrix.py tests/test_research_default_governance.py -q --no-cov`
  → **34 passed, 3 xfailed**: 12 deterministic PASS rows and three real-execution
  scenarios (9/10/15) `BLOCKED` as strict xfails; the paired comparison is
  `NOT_EXECUTED`. The capability-endpoint defect found during that run was fixed
  and the final result re-recorded in the dated validation report.
- Public chat now uses an explicit seven-path policy
  (`SQL_FACT` / `POLICY_RAG` / `PERSONALIZED_GRAPH` / `DETERMINISTIC_STAT` /
  `DYNAMIC_RESEARCH` / `CLARIFY` / `REFUSE`); the policy defines a RAG failure as
  `REFUSE`, never `DYNAMIC_RESEARCH`, and public chat currently classifies from
  the message (no automatic RAG-failure promotion exists). Low-risk scopes are auto-authorized by a
  deterministic server-side policy (`AUTO_AUTHORIZED`, approver
  `auto_policy:v1`); higher-risk scopes stay `PENDING_APPROVAL` for
  independent human approval. No LLM grants permission.
- A bounded in-process supervisor consumes only approved TaskRuns through the
  existing `execute_approved` path (1–3 per poll, gated by
  `ADMISSIONS_RESEARCH_WORKER_ENABLED` and full execution readiness including
  model credentials). Lease/fencing/timeout/expiry and container cleanup are
  unchanged; operator CLI/dispatcher remain available for controlled runs.
- Read contracts: `GET /api/v1/chat/research-runs/{run_id}/authorization-audit`
  and capability state via `/options.capability` plus SSE `research_intent.reasons`.
  The dedicated `GET /api/v1/chat/research-runs/capability` endpoint is
  verified for enabled / execution-ready / explicit prerequisite reasons.
  Aggregate reports state
  `数据来源: 已授权数据集 <dataset_ref>`.
- `BLOCKED` / `NOT_MEASURED` for real acceptance: no research model key, pinned
  sandbox image or authorized real admissions dataset exists in this
  environment, so a fresh real-model/real-data run was **NOT** re-run here.
  Earlier real-provider runs used synthetic data and are engineering evidence
  only. Provider billing remains unreconciled and independent production UAT
  was not performed. Production remains **HOLD**; `PRODUCTION_VALIDATED` is not
  claimed. Long-term user memory stays default-off and production-forbidden
  (audit conclusion only; unchanged).
- Companion record: [research-default governance validation](validation/research-default-governance-20261204.md);
  architecture detail: [architecture overview](architecture/README.md) and
  [product capabilities and boundaries](architecture/product-capabilities-and-boundaries.md).

## MiniMax research acceptance (2026-12-03, release v3.1.5)

This round continues the v3.1.4 baseline and is released as **v3.1.5** after exact-SHA CI. It adds
an isolated Python 3.11 Research Worker image/lock, model/endpoint approval
binding, fail-closed Java Catalog history reads, Host finalization of complete
research receipts, bounded Planner JSON, and metadata-only model-call logs.

- Managed sandbox run `research_88338385e55ab6f71f5bcab3f8a8c244` reached
  `SUCCEEDED` / `VERIFIED_RESEARCH` with `MiniMax-M3.1-Flash`; provider usage
  32,266 input / 1,371 output; independent SQL/sandbox Oracle passed.
- A frozen synthetic direct-engine stability suite produced complete research
  **19/24 = 79.2%**; all **19/19** provider-reachable complete attempts passed.
  Five attempts failed on provider connection/timeout with usage `unknown`.
  Partial-data handling **6/6** and no-history refusal **6/6**.
- Context A/B reduced input tokens **7.87%** with equal pooled quality (9/16
  both arms); the 15% target was not reached.
- Skills A/B reached 7/8 baseline vs 8/8 staged, at 7,250 → 34,534 prompt
  tokens; the staged policy remains opt-in.
- Independent Oracle directed probe: 32/32 invalid rejected, 12/12 valid
  accepted after `6ddfd9d`; it is not a blind holdout.
- Java Maven 24/24, Java/MySQL/Redis Compose parity, SSE, reader grants,
  Redis/MySQL outage recovery, two-replica shared Redis rate limit, Vue
  typecheck/tests/build all passed. The Docker daemon later became unreachable;
  subsequent direct-engine tasks did not use a container.
- Production remains **HOLD**. Six historical issues remain open. Full evidence:
  [`validation/minimax-final-acceptance-20261203.md`](validation/minimax-final-acceptance-20261203.md).

## Final freeze (2026-12-02, release `fda7dba` / v3.1.4)

The engineering freeze is based on the default branch after PR #245 was reviewed
and squash-merged as `cd68b4e`, then PR #246 was reviewed and squash-merged as
`fda7dba`; PR-head checks and default-branch CI (CodeQL, Python 3.10/3.11, lint,
Compose, Java, security) were green. Tag **v3.1.4** points at `fda7dba`. It is a
synthetic/demo source release, not a production deployment.

- Frozen 39-case real-model rerun on the candidate Python path: **39/39**
  deterministic content/citation checks, 0 critical, 0 HTTP non-200; SQL 15/15,
  edge/refusal 10/10, multi-turn 4/4, policy RAG 10/10; development 26/26,
  holdout 13/13. Latency p50 33.4 s / p95 50.0 s / max 114.1 s; 30/39 degraded,
  31/39 review-required. A private receipt exists; see
  [`validation/real-model-eval-20261202.md`](validation/real-model-eval-20261202.md).
- Keyless full-stack reproduction and the Java `/rank-comparison` contract are
  covered by the merged PR and its green CI; the demo remains synthetic.
- Issue disposition: #104/#147/#204/#216/#219/#220 stay OPEN with scoped
  external gates. None is closed by documentation or synthetic evidence.
- Verdict: engineering governance **PASS**, reproducible demo **PASS**, real
  model evaluation **PASS for the stated deterministic checks**, independent
  real-business validation **BLOCKED**, production **HOLD**, feature development
  **FROZEN**. Necessary maintenance and security fixes remain allowed.

## Engineering closeout (2026-12-02)

Default branch `master` includes the v3.1.0 engineering release. It is a
synthetic/demo source release; production acceptance remains **HOLD**.

- v3.1.0 baseline real-model business evaluation on the frozen
  consultation/RAG/Judge path: **36/39 (92.31%)**, 0 critical failures; SQL
  15/15, edge/refusal 10/10,
  multi-turn 4/4, policy RAG 7/10. The three failures are non-critical
  `policy_content_missing`; one passed on the single allowed retry, two returned
  empty model drafts twice. Full denominators, degradation and retry details:
  [`validation/real-model-eval-20261202.md`](validation/real-model-eval-20261202.md).
- Judge timeouts mark answers `JUDGE_UNAVAILABLE` for review but preserve drafts
  that already passed deterministic evidence/source gates; they do not discard
  normal answers. The observed timeout root cause was Qwen3 hidden reasoning,
  fixed in v3.1.2 by disabling thinking for structured Judge calls; the Judge
  remains diagnostic, not a mandatory gate.
- CI run `46639488818` failed only `No-Key Container Smoke Test`
  (`failure_probes.output_limit=false`). Fixed by streaming the negative probe
  while the container is alive; the real Docker probe now reliably triggers the
  64 KiB host bound. Assertions and safety limits were not weakened.
- Legacy PR queue: #215 superseded by #231; #221's security code extracted via
  #235; #217 and #218 are archived and closed, with complete patches verified
  against their PR heads and remaining production scope tracked by #216/#219.
- Remaining production gates are unchanged: authorized data rights, independent
  gold/reviewer, real provider billing reconciliation, real Context/UAT and
  capacity/SLO validation.

## Focused capability-gap governance (2026-12-02)

This round checked only #204, #216 and #219 on the v3.1.2 baseline and is
published as **v3.1.3**. It does not reopen the full engineering review, does
not merge archived PRs #217/#218 and does not change the production verdict
(**HOLD**).

- **#204 (`IMPLEMENTED` / `VERIFIED` for one representative case).** The
  bounded research sandbox now states its exact input/output contract in the
  skill, system prompt, tool description and task message; sandbox exit/oracle
  failures emit bounded diagnostics and container cleanup retries before
  failing closed. One real business case ran through the formal entry
  (`/api/v1/chat/research-runs` → independent admin approval → dispatch CLI →
  Deep Agents → Docker sandbox → private report readback) with SiliconFlow
  `Qwen/Qwen3-Coder-30B-A3B-Instruct`, ending `NEEDS_REVIEW` with a verified
  aggregate report; a second session received 404. The model received only
  coverage/receipt metadata, never raw admission rows. Real data rights,
  independent review and production deployment remain external.
- **#216 (`PARTIALLY IMPLEMENTED`).** Ordinary chat, Judge and Deep Agents keep
  their bounded call sites, timeouts, bounded retries and provider-usage
  observation; Deep Agents additionally has an explicit model-call limit. This
  round added bounded `Retry-After` / rate-limit-reset handling, `429`/retry
  metrics and chat-repair usage observation. Distributed RPM/TPM/concurrency
  enforcement and real provider-contract values remain `BLOCKED` on an
  operator-authorized quota; no contract was invented.
- **#219 (`VERIFIED` for the current opt-in layer; production gates open).**
  Classification, storage, read/update/delete, owner credentials, CAS, expiry,
  session isolation and production-off gating are covered by existing targeted
  tests. No code gap required a change. Real identity binding, backup
  retention/erasure and real-model memory effect remain external gates.

Verification for this round is deliberately scoped: focused Python tests
(`tests/test_llm_retry_after.py` plus affected chat/research/sandbox suites),
`ruff check .`, `ruff format --check .`, `git diff --check`, and the one paid
real-model case above. The frozen 39-case evaluation and the full ~2,000-test
suite were not re-run. Provider billing remains `NOT_MEASURED`; recorded usage
for the successful formal case was 27,767 input / 1,056 output tokens.

## Keyless demo closeout (2026-12-02, baseline `d98853c`)

A clean worktree from the accepted `v3.1.3` / `d98853c` master reproduced the
keyless full-stack demo without an API key: Vue on Nginx, Java Gateway, Java Catalog,
MySQL 8.4, Redis, FastAPI and Worker. The scoped checks verified Catalog
filtering/cursor pagination/provenance, the Chat citation and both refusal
paths, and the Java read-only/index boundary. Exact commands, results and the
reused approval → Worker → private-report receipt narrative are in
[`validation/demo-closeout-20261202.md`](validation/demo-closeout-20261202.md).
The FastAPI OpenAPI (`/docs`, `openapi.json`/`.yaml`) covers Python routes only;
Java `/api/v1/catalog/**` is documented in [`java-microservices.md`](java-microservices.md).
The earlier checkout's 45 uncommitted changes were preserved in a fresh private
snapshot before this work; no full Python suite, frozen 39-case evaluation or
649-case RAG run was re-executed, and no paid call was made.

Issue disposition for this ledger (all stay OPEN unless an external gate is
explicitly cleared):

| Issue | Mainline state | Disposition / release condition |
|---|---|---|
| #104 | Real-provider 39-case rerun is 39/39 deterministic content/citation checks on owner-attested frozen cases, not accuracy or independent gold | OPEN; needs authorized data rights, independent gold/reviewer and provider billing reconciliation |
| #147 | Context, Skills and Memory A/B runs are recorded (Context `-7.87%` input tokens with no significant pooled quality change; Skills `7/8→8/8` at higher prompt cost; Memory A/B/C no stable benefit at `+37%` input tokens). Independent reviewer and production-like UAT remain. | OPEN; needs an independent reviewer and a controlled production-like UAT environment (the same-protocol A/B runs are already recorded, with negative results preserved) |
| #204 | Opt-in flow implemented; v3.2.0 formal-entry real-model run closed the managed sandbox execution leg on synthetic data: auto-approval and distinct-admin approval each reached `SUCCEEDED` / `VERIFIED_RESEARCH`, partial data `NEEDS_REVIEW`, no-history refusal with 0 model calls (`docs/validation/harness-e2e-20261205.md`) | OPEN; needs authorized data/version manifest, independent operator identity and enabled non-production environment acceptance |
| #216 | **Shared governor implemented and worker-connected (2026-12-05).** RPM/TPM/concurrency via Redis Lua, TTL leases, task budgets, chat/judge/Deep Agents admission; worker pins and imports `redis`; Redis-required/fail_closed rejects instead of silently degrading, dev fallback observable; two OS processes share a test quota with released leases; v3.2.0 LocalBackend real research had 23 admitted calls, and v3.2.1 proved 8 real research calls used RedisBackend with usage settled | `IMPLEMENTED / VERIFIED` on a **local engineering test quota**; real provider quota contract, real 429 observation, deployed-Redis outage and invoice reconciliation remain external, so production acceptance stays OPEN |
| #219 | **Semantic memory implemented (default OFF).** Shared vault identity, explicit writes, screening, dedupe/TTL/delete, embedding retrieval, bounded inert injection; real MiniMax A/B/C showed no stable benefit (+37% input tokens) | `IMPLEMENTED / VERIFIED`; real identity binding, retention/erasure policy and a larger independent memory-effect study remain external, so production memory stays OPEN/OFF |
| #220 | Distributed rate-limit code and CI verified; production acceptance not performed | OPEN; needs approved data/manifest with exact trusted-proxy CIDRs, managed-Redis HA/failover, SSE capacity and sustained capacity/SLO evidence |

Ownership boundary: the Gaobao Advisor repository owns the code and metrics in
this ledger. The customer-service agent and beauty-industry RAG system are
earlier-phase, separate repositories; their code contributions and evaluation
numbers are attributed to their own repos and are not merged into this one.

## Final governance round (2026-12-02)

This round closes the remaining engineering defects on the v3.1.0 baseline and
is published as the **v3.1.2** patch release. It does not change the production
verdict (**HOLD**).

### Answer path (`IMPLEMENTED` / `VERIFIED`)

- Empty provider streams are retried once with the same bounded budget as a
  retryable HTTP status.
- When a knowledge draft is empty or rejected by a deterministic gate, the
  answer is an extractive, cited reply built from the retrieved corpus rather
  than a content-less template. Only corpus prose is quoted; synthetic school
  examples are removed.
- Two deterministic knowledge-answer gates were added: the draft must share a
  4-gram with retrieved evidence (`POLICY_EVIDENCE_UNGROUNDED`) and must not
  present a fictional demo institution (`SYNTHETIC_SCHOOL_CLAIM`). SQL answers
  are exempt because the demo rows are legitimately synthetic.
- The diagnostic judge has a whole-round budget
  (`GAOBAO_JUDGE_TOTAL_TIMEOUT_SECONDS`, default 8 s); deterministic
  hallucination detection still runs on timeout, so review flags are kept
  without letting scoring dominate latency.
- The `JUDGE_UNAVAILABLE` root cause is fixed: Qwen3-class models were spending
  hundreds of hidden reasoning tokens per dimension, exceeding the diagnostic
  budget. Judge calls now disable thinking for structured grading
  (`GAOBAO_JUDGE_DISABLE_THINKING=auto`) and fall back once if a provider rejects
  the vendor field. Three representative real-model cases scored all dimensions
  in 2.8–5.4 s; the frozen 39-case suite was intentionally not re-run.
- Provider usage observation now covers chat drafts, Judge calls and Deep Agents
  through the existing Prometheus registry: model, provider, input/output
  tokens, cached prompt tokens, call count and latency. Cost is an optional
  local estimate under an operator-supplied CNY rate card; the provider invoice
  remains `NOT_MEASURED`.

Final 39-case real-model rerun on the frozen cases and isolated evaluation
database (SiliconFlow `Qwen/Qwen3-8B`), executed on the final-freeze candidate:
**39/39 deterministic content/citation checks**, 0 critical failures, 0 HTTP
non-200; SQL 15/15, edge/refusal 10/10, multi-turn 4/4, policy RAG 10/10;
development 26/26, holdout 13/13. Latency p50 **33.4 s**, p95 **50.0 s**, max
**114.1 s** (v3.1.0 baseline p50 34.3 s / p95 63.1 s / max 324.1 s). 30/39
answers are marked degraded and 31/39 require review; review reasons are
dominated by deterministic numeric-attribution flags
(`UNATTRIBUTED_NUMBER` 14, `UNVERIFIED_NUMERIC_CLAIM` 10), with
`JUDGE_UNAVAILABLE` on only 3 cases.
The Judge timeout root cause is fixed and verified on representative cases
after the baseline run; provider usage is observable, while provider billing
remains `NOT_MEASURED`. The earlier ledger quoted p50 30.7 s / p95 40.6 s / max
41.8 s, but no receipt for those figures was retained; the reproducible
final-freeze receipt is the authority and replaces them. Evidence:
[`validation/real-model-eval-20261202.md`](validation/real-model-eval-20261202.md).

The 39/39 result is a deterministic content/citation pass rate on the frozen
owner-attested cases; it is not model accuracy, independent gold, real
admissions accuracy or an answer to the review-required flags. The holdout
13/13 includes `GAOBAO-REAL-RAG-018`, which directed the policy-fallback fix, so
the holdout split is not an independent generalization estimate.

### Java deterministic data query (`IMPLEMENTED` / `INTEGRATED` / `VERIFIED`)

- `GET /api/v1/catalog/admissions`,
  `/api/v1/catalog/schools/{id}/admissions`, `/api/v1/catalog/majors` and
  `/api/v1/catalog/meta` provide typed DTOs, validated filters, cursor
  pagination and a unified `{code, message}` error envelope.
- The Vue data explorer calls the admissions endpoint through the existing
  Gateway route.
- `mvn verify` passes 18 Catalog tests plus 8 Gateway limiter tests. A real MySQL 8.4 + Redis 7 + Gateway run
  returned typed rows, provenance and bounded errors; `EXPLAIN` used the
  covering `ix_adm_history_scope_rank` index for counts and `ix_adm_lookup` for
  school history. Frontend `vitest` (130 tests), `vue-tsc` and `vite build`
  pass. Details: [`java-microservices.md`](java-microservices.md).

### Architecture and repository (`IMPLEMENTED` / `MERGED`)

- Removed the unused root `agent.py`, `gaokao_data.py`, `ratelimit.py` and
  `kb_retriever.py` re-export shims; remaining scripts import
  `server.services.kb_retriever` directly.
- Archived the static `h5/index.html` demo under `legacy/h5/`.
- Extended the module-ownership/compatibility ledger with the Java admissions
  capability, deployment profiles and dependency direction.
- `java-services/*/target/` is now git-ignored.
- The Dev Workbench `recommend`/`audit`/`doctor`/`maturity` pass was run
  read-only. `doctor` reports no drift. Its generic secret heuristic flags
  `.env.example`, test fake keys and local benchmark URLs; the repository's own
  Secret Scan check remains the authority and no real credential was found.
  The workbench's `ENGINEERING_PROFILE.yaml`/`CLAUDE.md` warnings are optional
  controls and were not added as governance-only files.

### Remaining external gates

Authorized data rights, independent gold/reviewer, provider billing
reconciliation, real Context A/B/UAT and capacity/SLO validation remain
`BLOCKED`/`NOT_MEASURED`. PR #217 (provider governor) and #218 (memory
productionization) remain deferred to #216/#219; #220's distributed rate-limit
production acceptance remains open. No production sign-off is claimed.

## MiniMax real-model acceptance (2026-12-01)

Real MiniMax pay-as-you-go calls (国内站 OpenAI 兼容, `MiniMax-M3.1-Flash`) through
the managed Deep Agents lifecycle against the isolated evaluation database. Full
evidence and boundaries: [`validation/minimax-real-acceptance-20261201.md`](validation/minimax-real-acceptance-20261201.md).

- Function-calling preflight: raw SDK tool-call round-trip and ChatOpenAI multi-turn
  flow PASS; `reasoning_content` may appear but is not preserved by `ChatOpenAI`
  1.3.0 (upstream limitation) and is never logged or user-visible.
- Deep Agents Harness: 3/3 representative scopes (法学/北京, 经济学/湖北,
  行政管理/江苏) reached `VERIFIED_PARTIAL_RESEARCH` with two independent SQL
  receipts and `VERIFIED_DESCRIPTIVE_ANALYSIS` sandbox output; TaskRun terminal
  state `NEEDS_REVIEW`. Two scopes succeeded through the official dispatch CLI;
  法学/北京 succeeded through the same managed `execute_approved` function after
  flaky `unverified_finish` CLI attempts (retained as evidence; no limits raised).
- Context A/B (2 trials × 2 arms × 8 frozen cases): 5/8 in both arms, no holdout
  regression, median holdout token delta −917.5; significance `NOT_ESTABLISHED`.
- Cost: recorded usage 236,725 prompt / 32,373 completion tokens ≈ ¥0.365 at the
  2026-12-01 CNY snapshot; ≈ ¥0.035 per successful research task; billing
  `NOT_RECONCILED` (no platform invoice). Well under the ¥10 round cap.
- Architecture: research clients read independent `RESEARCH_LLM_*` config; the
  hardcoded 400/600/1800/320 output caps were replaced by a bounded
  `RESEARCH_LLM_MAX_OUTPUT_TOKENS` (default 4096, max 8192). No gate, approval,
  Oracle or evidence check was weakened. Production deployment and real
  admissions quality remain `NOT_MEASURED`.

## Current product and architecture

| Capability | Code path / business integration | Evidence | Status and boundary |
|---|---|---|---|
| Standard consultation | `server/routes/chat.py` → deterministic intent routing → `server/graph/` preparation → SQL/RAG evidence and final-answer gates → persisted SSE response | Required CI on the release head plus the 2026-12-02 real-model 39-case run | IMPLEMENTED / INTEGRATED / MERGED / VERIFIED for the measured cases; real admissions quality NOT_MEASURED |
| Dedicated volunteer-plan audit | No user-facing plan submission or audit route | [`tests/test_synthetic_decision_card_e2e.py`](../tests/test_synthetic_decision_card_e2e.py), [`benchmarks/decision_card_business_eval.py`](../benchmarks/decision_card_business_eval.py) cover synthetic decision cards only | NOT IMPLEMENTED as a user workflow; synthetic admin fixture is not user-plan validation or an admissions recommendation; input/output/rule contract required before scope |
| Data-source manifest and row lineage | Industrial SQL evidence path in `server/services/industrial_admissions.py` and manifest validation | PR #203 and its tests, merged before reviewed baseline | IMPLEMENTED / INTEGRATED / MERGED; real-source authorization remains external |
| Chat complex-research request | `server/routes/chat.py` → seven-path classifier + capability gate → structured form → `server/routes/chat_research_runs.py` → server-side authorization policy → session-owned private journal → in-process supervisor / operator worker; request does not execute a model | PRs #205–#208; `tests/test_chat_research_runs.py`; 2026-12-04 governance worktree contract tests | IMPLEMENTED / INTEGRATED / VERIFIED for deterministic contracts; default-on when configured (merged as PR #250); real-data/real-model acceptance `BLOCKED`, production **HOLD** |
| Approved research execution | `server/routes/admissions_research_runs.py` → `server/agent/admissions_research_taskrun.py` → dedicated worker → `server/agent/admissions_deepagents.py` | Managed TaskRun, approval and evidence-integrity tests; optional SDK no-network CI smoke | IMPLEMENTED / INTEGRATED; real provider/data and operational deployment NOT_MEASURED |
| SQL/RAG and provenance | MySQL/SQLAlchemy, `server/services/rag.py`, BM25 and optional configured embeddings | CI tests, redistribution gate and source/row-lineage regressions | VERIFIED against bundled synthetic data; genuine data rights and source correctness need external review |
| Context and session snapshots | `server/agent/chat_context.py`, encrypted SQL snapshot path and explicit opt-in preference vault | Unit/integration regressions and standard local Compose CI | IMPLEMENTED / INTEGRATED; personal-data privacy acceptance and real-user value NOT_MEASURED |
| Skills and Sandbox | `skills/gaokao/`; bounded admissions analysis sandbox and separate coding fixtures | Synthetic safety tests and CI Docker isolation probes, including real output-limit/timeout negative probes | IMPLEMENTED; bounded test scope VERIFIED; production multi-tenant isolation NOT validated |
| Agent Eval and optimizer gates | `benchmarks/`, independent SQL/gold checks and review-only optimization registry | CI synthetic baselines plus the 2026-12-02 final real-model 39-case rerun (39/39 content/citation pass, 0 critical; 31/39 review-required) | IMPLEMENTED / PARTIALLY VERIFIED for the stated cases; independent gold, cost reconciliation and production improvement NOT_MEASURED |
| Full-stack application | Vue 3, FastAPI, Java Gateway/Catalog, MySQL, Redis, Worker and Compose | Exact-release SHA CI and Java Services workflow; local Java/Gateway standard topology run | IMPLEMENTED / INTEGRATED / MERGED / VERIFIED for synthetic behavior; no production deployment claim |

## Verification snapshot

The [v3.1.0](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.1.0)
engineering release points at the default-branch commit recorded on GitHub. Its
required CI covers Python 3.10/3.11, Ruff, MySQL/Redis/Admin, frontend
tests/build, no-key container and real Docker Sandbox negative probes, full
Compose, Java Maven/Compose, security, redistribution and secret scans, and
optional Deep Agents SDK construction without provider calls. These are
engineering verification results, not real-provider, real-data or production
acceptance. The release is explicitly a synthetic demo and does not claim real
admissions service readiness.

The exact current head and its checks are always obtained from GitHub. Avoid
copying a SHA into additional documents as a live pointer.

## Local validation work, 2026-11-28

This is a dated local validation snapshot against `origin/master` at
`8b636dbc76c35f85714cb3f6d74294eb9f9a2737`. Exact-head CI and CodeQL passed.
At audit time, PRs #215/#217/#218/#221 and Issues #104/#147/#204 were open; the
v3.0.0 Preview remained a synthetic prerelease.

### Existing evaluation assets

The default branch contained 3 graph-contract smoke cases, 30 scripted
read-only harness cases, an 8-case synthetic decision-card baseline, and 20
synthetic ground-truth draft cases (`PENDING_HUMAN_REVIEW`). The authorized
research evaluator is an offline contract for private gold and receipts; no
authorized real-data manifest was present. Scripted stubs do not measure model
quality, provider tokens, billing or real admissions accuracy.

### Local admissions snapshot and isolated ETL

A local read-only audit found a four-year historical admissions snapshot.
Its redistribution rights are not independently verified, so it is not
authorized E3 data and was not sent to any external model. The ETL made an
isolated schema-compatible copy and emptied personal conversation tables; the
original snapshot was not modified. Full hashes, source path, schema manifest,
private receipts, gold cases and review queue remain outside Git with
owner-only permissions.

| Domain | Local snapshot coverage |
|---|---:|
| Admission history | 400,194 rows, 2022–2025, 31 source provinces |
| Institutions / majors | 3,020 / 215; 22 major categories |
| One-score-one-rank | 66,420 rows; 30 provinces |
| Enrollment plans | 14,665 rows; 2024–2025 only |
| Populated `min_score` / `min_rank` | 100% / 97.69% |
| Populated `avg_score` / `max_score` | 0.02% / 0% |

Important scope: school-level rows (`major_id IS NULL`) and major-level rows
must not be joined as if they had the same grain; Hainan uses a 900-point scale;
province in history/plans is the candidate source province. Major-level
history exists only for 2024. The sample includes private conversation rows,
but those rows were excluded from the evaluation copy. See the private local
manifest for file hash and full aggregate data-quality details.

### Candidate gold and human review

The official private Round 1 review queue contains 60 business candidates:
22 SQL, 13 policy RAG, 13 multi-turn and 12 edge/refusal. The split is 41
development / 19 holdout, with exact-query and institution/corpus-source
leakage checks passing. The user explicitly confirmed completion of the Round 1
case review; 60 cases are now `APPROVED` by owner chat attestation. The
reviewer's independent identity is not separately verified, so this is not an
independent E3 gold sign-off.

An exploratory 145-case expanded draft (35 SQL, 20 RAG, 20 multi-turn, 20
edge/refusal, 30 security and 20 runtime) and a separate 25-scope
complex-research draft remain private and unreviewed. They are not formal gold.
All 25 research scopes are partial-only and cannot satisfy the current
research contract's full-coverage positive cases. The initial oracle-labeled
case-generation helper was not retained in the persistent tree; round-1
selection/splitting is reproducible from the private draft, but regenerating
all oracle facts from the source snapshot is not. Human review must happen
before any expansion or quality score is treated as acceptance evidence.

### Agent, harness, security and system checks

| Check | Local result | Boundary |
|---|---|---|
| Full Python suite | 1,940 passed, 46 skipped | Synthetic/unit/integration fixtures; not real-model acceptance |
| MySQL 8.4 + Redis 7 targeted integration | 40 passed | Isolated local containers |
| Security/session/Sandbox focused suite | 213 passed | Named regressions only; not sandbox certification |
| PR #222 exact-head GitHub CI | Passed | Python 3.10/3.11, Lint, MySQL/Redis, full Compose E2E, no-key container, security, secret scan, redistribution and CodeQL |
| Synthetic deterministic business baseline | 8/8 | Independent SQL oracle over fictional data |
| Scripted read-only harness | 30/30 | Not an LLM comparison |
| TaskRun lifecycle / crash recovery | 8/8 / 1/1 | Synthetic/injected-worker outcomes |
| Scripted Context A/B | 4/4 holdout and 4/4 development per arm | Observation bytes 15,613 → 12,211; tokens/model benefit `NOT_MEASURED` |
| SQL/RAG serial vs parallel | P95 35.91 / 39.23 ms | Decision `HOLD`; no significance or production gain |
| Private SQL-oracle/application comparison | 137 checks, 0 mismatches | Internal agreement only; no source correctness claim |
| SiliconFlow tool-call compatibility probe | 1 synthetic tool call returned; 182 input / 123 output tokens | Capability smoke only; billing not reconciled and no business evaluation |
| Synthetic decision-card model probe | 1 case blocked as `planner_failed`; usage unavailable | Not a pass; synthetic data only; no admission or personal data sent |
| Local synthetic SQLite Compose + browser consultation | API, frontend, Nginx health 200; synthetic disclaimer rendered | No real model; response was degraded/no-key |
| Local full Java/MySQL/Redis/Worker Compose build | Blocked | Registry TLS timeout resolving Java runtime base image; exact-head CI full Compose E2E passed separately |
| Locust | Not measured | Local Python namespace conflict prevents `zope.event` import |
| One-request-per-client synthetic latency diagnostic | 1/5/10/20 clients all HTTP 200 | Not sustained load or SLA; P50/P95 200/200, 208/263, 302/576, 641/1,237 ms |
| Real-model agent evaluation, SiliconFlow `Qwen/Qwen3-8B` | **39/39 deterministic content/citation checks**; SQL 15/15, edge 10/10, multi-turn 4/4, policy RAG 10/10; development 26/26, holdout 13/13; 0 critical; latency p50 33.4 s / p95 50.0 s / max 114.1 s | 39 owner-attested cases on the isolated real-data copy; 30/39 answers marked degraded and 31/39 review-required (dominated by deterministic numeric-attribution flags; `JUDGE_UNAVAILABLE` only 3); provider usage is observable but billing remains `NOT_MEASURED`; holdout is not independent after the targeted `-018` fix; see [the frozen receipt summary](validation/real-model-eval-20261202.md) |

The SQL-oracle cross-check receipt and candidate case files remain private, but
the one-off cross-check helper source is not retained in the repository. The
137-check result is recorded evidence, not yet a fully reproducible benchmark
command.

### Merged correctness fixes

The default-branch one-score-one-rank lookup omitted `subject_type`; in the
local snapshot, 23,499/40,645 province/year/score keys (57.82%) occur under
multiple tracks. PR #222 added requested-track-first lookup,
uses explicit track aliases when needed, keeps fallback queries track-specific,
and refuses scores below the available band. A private cross-check changed
from 10 mismatches in 15 probes to 0. Regression tests also verify the fallback
source track. The Deep Agents model-ID allowlist accepts one slash-qualified
provider model ID such as `Qwen/Qwen3-8B`. PR #222 merged at
`830cb23a83f0c76e4b80cb40f68943f5015d6914`.

### Candidate correctness fixes under real-model evaluation

A 39-case real-provider run on the isolated real-data copy exposed more defects.
The router, knowledge-intent, judge-availability, numeric-scope and unverified
entity fixes are on candidate branch `fix/policy-rag-answer-gates-20261201`
(PR #228); the judge budget and the harness provider timeout became
operator-configurable with unchanged defaults.

| Finding | Effect | Fix state |
|---|---|---|
| Managed-research router matched `大学生活规划…` and replaced the policy answer with a research notice | Policy question never answered | Fixed on PR #228 |
| Knowledge-intent keywords missed explanatory phrasings | Corpus-answerable question answered with a profile question | Fixed on PR #228 |
| LLM-as-Judge cannot finish its per-dimension budget against this model | An unscored judge replaced a clean model draft with the content-less fallback template | Fixed on PR #228 — the draft is served with a review flag; the judge latency gap itself remains |
| Numeric-containment gate rejects policy prose with unquoted numbers | Whole policy answer discarded | Fixed on PR #228 — hard gate scoped to admissions-fact numbers; generic counts stay diagnostic |
| Entity regex read generic prose (`创新或管理`) as a fabricated major | Clean policy draft rejected | Fixed on PR #228 |
| A draft naming a school/major with no retrieved evidence could be served when the judge was unavailable | Ungrounded school recommendation | Fixed on PR #228 — unverified named entities fail closed |
| Harness provider timeout fixed at 20 s | Every ablation arm call timed out | Timeout now configurable; default unchanged |
| Product always renders the synthetic-data disclaimer | Real rows are presented as synthetic | Not fixed — product statement about the shipped demo build |

Real admissions rows were sent to the provider under the owner's explicit
authorization; no personal conversation rows were sent. Source rights and
independent reviewer identity remain unverified. Provider usage is now observable
but billing remains `NOT_MEASURED`; the real-model Context A/B arm could not complete
(`provider_error_usage_unknown`), the full local Compose is blocked, and no
business UAT or production sign-off was performed. The verdict remains
**HOLD**; none of these results closes E1–E4 or establishes
`PRODUCTION_VALIDATED`.

### Policy answer-gate remediation, 2026-12-01

PR #228 fixed five delivery/gate defects found while re-validating the policy
cases: an unscored judge discarded clean drafts; generic prose was read as a
fabricated major; the numeric gate rejected non-admissions numbers; two
knowledge phrasings missed the intent list; and an unverified named school
could be served when the judge was unavailable. A fresh 39-case real-model run
then passed **35/39 (89.7%)**: SQL 15/15, edge/refusal 10/10, multi-turn 4/4,
policy RAG 6/10; development 23/26, holdout 12/13.

The single remaining critical case is a retrieval miss (the answer cites the
wrong corpus group), not a fabricated claim. 33/39 answers are still served
degraded because the judge cannot finish inside a low per-dimension budget;
they are now served with a review flag instead of being replaced by the
content-less template. This is an engineering improvement on the owner-attested
capability set, not independent gold acceptance, real admissions quality or a
production sign-off. See the
[remediation record](audits/policy-answer-gate-remediation-20261201.md).

### Final closeout delivery, 2026-12-01 (PR #229)

Base: `master` = `0cd13a06129f4851355475d07fecc358a36e724a` (PR #228).
The closeout work was delivered to the default branch through PR #229
(branch `fix/policy-rag-closeout-20261201`). The full local Python suite on
that head passed: **1,974 passed, 46 skipped, 0 failed**; Ruff `check` and
`format --check` were clean, and all required default-branch CI checks passed
on the exact PR head.

Fixes delivered in PR #229:

- The judge received retrieved evidence as a Python list, so every school,
  major and number was compared by list-element identity instead of substring
  containment. Evidence is now joined to one text block and the detector also
  accepts a list defensively.
- Major-name regex captures glued to prose (`而临床医学`), and the
  `非官方数据 → source_missing` false positive, no longer raise hard flags.
- `G4_life_planning` has explicit planning triggers, and a group selected by a
  direct trigger now contributes its best matching chunk even when no chunk
  clears the per-chunk BM25 floor, so a selected group always has a citation.
- A subjective judge `fail`/`needs_rewrite` no longer replaces a draft that
  already passed the deterministic gates; it is a `JUDGE_LOW_QUALITY` review
  signal. Hard entity/contradiction/attribution/admissions-number signals still
  fail closed.
- Deterministic template answers no longer wait for the paid diagnostic judge.

Focused local re-run (the same 10 policy cases, private harness, provider
`Qwen/Qwen3-8B`, draft budget 300 s, judge budget 20 s):

| Local slice | Before (0cd13a06) | PR #229 head |
|---|---:|---:|
| Policy RAG | 6/10 | **8/10** |
| Critical retrieval miss (uncited corpus group) | 1 | **0** |
| `policy_content_missing` | 3 | **2** |

The two remaining misses are generation/grounding, not retrieval or scoring:
one turn hit the 300 s provider draft timeout and served the deterministic
fallback (no substantive content), and one served a draft that paraphrased the
rule without sharing the evidence 4-gram used by the grader. This is a **local
subset on modified code**; it is not a new 39-case full-suite score, and the
2026-12-01 full-suite result was **35/39 on `0cd13a06`**; the current 2026-12-02 full run is recorded in the closeout section above. The private
receipt is `evidence/policy-closeout-20261201.json` (sha256 `64765a9e…`).

External-model latency and judge limits measured on this head: model
generation consumed 35.2 s of a 35.4 s SQL turn and 42.2 s of a 42.3 s policy
turn; routing/SQL/RAG preparation was 0.04–0.11 s; deterministic
finalization/persistence was under 0.05 s when the judge was skipped; a
deterministic edge refusal completed in 0.04 s. That run used a 20 s judge
budget via `GAOBAO_JUDGE_TIMEOUT_SECONDS`; the code default remains 15 s. The
diagnostic judge still adds up to its configured budget only for successful
model drafts, and it still cannot return a verdict for every draft inside that
budget during the 2026-12-01 run. The 2026-12-02 root-cause fix (disable Qwen3
hidden thinking for structured Judge calls) was verified on three representative
cases after that run; the frozen 39-case suite was not re-executed.

### Not measured in this round

| Item | State | Why it stays open |
|---|---|---|
| Real research Harness outcome | `NOT_MEASURED` | The approved-research path is merged and CI-verified in synthetic/injected-worker tests; no authorized real-provider research run was performed |
| Provider token usage and cost | USAGE `OBSERVABLE`; BILL `NOT_MEASURED` | Chat/Judge/Deep Agents now record provider-reported tokens, cache hits, calls and latency; cost is an optional local estimate and no invoice reconciliation exists |
| Real-model Context A/B | `NOT_MEASURED` | The real-model arm stopped with `provider_error_usage_unknown`; only the scripted stub comparison exists |
| Real admissions quality, source rights, independent gold | `NOT_MEASURED` | The owner-attested Round 1 review is not an independent gold sign-off, and source rights are unverified |
| Real-research Harness / production-like UAT | `BLOCKED` | Requires an authorized environment, real credentials and operational sign-off |

Local engineering delivery is therefore **not** production acceptance: the
consultation path is implemented, integrated, merged and verified for
synthetic behavior, while real-provider quality, real-data authorization,
privacy acceptance and operational sign-off remain open. The verdict stays
**HOLD**; no `PRODUCTION_VALIDATED` status is claimed.

### Legacy pull requests — final disposition, 2026-12-02

| PR | Subject | Disposition | Evidence / remaining condition |
|---|---|---|---|
| #215 | Admissions-history composite index | **Closed, superseded** | The index, forward migration, legacy-adoption exemption and tests landed via #231. The duplicate branch can be deleted; the original PR remains for history. |
| #217 | Shared LLM resource governor | **Re-implemented in v3.2.0** | A distilled Redis governor + task budget landed instead of the huge archived gateway (archived patch retained). Production quota/429/outage contract remains external (#216). |
| #218 | Four-layer memory production governance | **Partially superseded in v3.2.0** | Semantic memory landed on the existing vault identity with explicit opt-in; AES-GCM/consent/audit from #218 are not adopted. Production identity/retention/effect gates remain external (#219). |
| #221 | Distributed rate-limit clock/proxy hardening | **Closed after extraction** | The Python clock/Retry-After/trusted-proxy fixes landed in #231; the Java Catalog limiter, Nginx proxy/`/ws/` edge and industrial Compose requirements landed via #235. The branch's load-report and working-session documentation was intentionally not carried; #220 tracks production capacity/failover acceptance. |

No unique engineering result was discarded: the valuable #215/#221 code is on
`master`, and #217/#218 remain available with archived patches plus their
production-gate Issues. Issues #104, #147, #204, #216, #219 and #220 remain open
with scoped acceptance criteria; none is marked complete without real external
evidence.

### Local main-checkout work, 2026-12-01

The original `gaobao-advisor` checkout still carries its 45 uncommitted changes
(31 modified + 14 untracked). They were classified and saved privately as a
tracked patch, an untracked archive and a path list, and were not applied over
parallel work. The patch applies cleanly to the recorded base, the archive
contains all 14 untracked paths, and the saved classification records the
recovery entry point and the per-group owners. No live credential is present
in the saved artifacts. Credential rotation after the historical exposure
remains an owner action.

## External acceptance still pending

| Acceptance | Status | Required evidence / owner dependency |
|---|---|---|
| E1: real provider experiment on frozen synthetic business cases | PARTIAL / VERIFIED for the stated checks | The consultation lane was measured on 39 owner-attested cases: the final-freeze rerun is 39/39 content/citation pass with 0 critical (v3.1.0 baseline 36/39; 2026-12-01 run 35/39). The Judge timeout root cause is fixed and verified on 3 representative cases. The holdout split is not independent after targeted remediation; independent gold, provider billing and real admissions accuracy remain `NOT_MEASURED` |
| E2: Context / Skills / Memory comparison | PARTIAL / BLOCKED for production UAT | MiniMax `MiniMax-M3.1-Flash` completed a real Context A/B (2 trials × 2 arms × 8 frozen cases, 4 holdout): 5/8 in both arms, no holdout regression, median holdout token delta −917.5; significance `NOT_ESTABLISHED`. The earlier `provider_error_usage_unknown` arm was superseded by this run. Production-like UAT, identity/privacy acceptance and real-user value remain `BLOCKED` |
| E3: authorized real admissions data and independent gold | BLOCKED | Owner authorized external transfer and owner-attested Round 1 review; source rights and independent reviewer identity remain unverified, with protected evaluation environment still required |
| E4: production-like deployment and UAT | BLOCKED | Authorized environment, privacy/security review, TLS/credential controls, backup/restore and failure recovery, actual user acceptance and operational sign-off |

No production metrics, real admissions accuracy, model quality improvement,
token savings, cost savings or SLA are asserted here. Synthetic evidence cannot
close these gates.

## Open acceptance Issues

Live state checked on 2026-12-15: all six external production acceptance
Issues are **OPEN**, each labelled `external-validation` and
`not-blocking-for-portfolio`.

- [#104](https://github.com/Xander-Xai/Gaobao-Advisor/issues/104) owns E1 and
  E3: real-provider business evaluation and authorized admissions evidence.
- [#147](https://github.com/Xander-Xai/Gaobao-Advisor/issues/147) owns E2 and
  E4: controlled context/harness comparisons and production-like acceptance.
- [#204](https://github.com/Xander-Xai/Gaobao-Advisor/issues/204) records the
  user-facing research integration; implementation is merged, while enabled
  environment acceptance remains pending and is not a real-model result.
- [#216](https://github.com/Xander-Xai/Gaobao-Advisor/issues/216): real provider
  quota, 429 and outage contract for the shared LLM resource governor.
- [#219](https://github.com/Xander-Xai/Gaobao-Advisor/issues/219): real identity
  binding, retention/erasure policy and a larger independent memory-effect
  study.
- [#220](https://github.com/Xander-Xai/Gaobao-Advisor/issues/220): distributed
  rate-limit production acceptance (trusted-proxy CIDRs, managed-Redis
  failover, SSE and sustained capacity/SLO evidence).

Keep all six open until their explicitly scoped acceptance criteria are met;
do not count old Draft PR or historical SHA state as current evidence.

## Legacy extraction round, 2026-12-01 (branch `fix/legacy-extraction-20261201`)

Minimal, self-contained deltas were extracted from two retained legacy PRs
instead of force-merging whole outdated branches:

- PR #215: `ix_adm_history_scope_rank` (province, year, subject type, major,
  `min_rank`) on `admission_scores`, its forward migration `20261127_0010`,
  the legacy-adoption exemption in the historical baseline, schema-contract
  support for ignoring a post-baseline index, and migration tests. The
  tracked-file-ceiling hunk (805 → 860) was deliberately not extracted.
- PR #221: the Redis token-bucket decision now persists a non-regressing
  logical time and returns an actionable `Retry-After`; the admin sliding
  window uses the same non-regressing clock; the industrial profile rejects
  missing, invalid or world-wide trusted-proxy CIDRs. The Java gateway, Nginx,
  CI-script and load-report hunks stay with PR #221 and its own acceptance.

The harness provider timeout now has one owner: `config.loader.provider_timeout_seconds()`
reads `GAOBAO_PROVIDER_TIMEOUT_SECONDS` for the approved research engine, the
Deep Agents adapter, the native TaskRun harness and the Context A/B benchmark.
The code default stays 20 s; this closes the documentation gap where only the
benchmark was configurable. PR #217 (shared governor) and PR #218 (layered
memory) remain retained and externally blocked — see the classification table
above; no partial extraction was safe for either.

Evaluated dataset version was reconciled in the private workspace: the clean
baseline is reproducible byte-for-byte from the source snapshot; the working
copy had only evaluation-written application rows, not changed admissions rows.

## Real business acceptance, 2026-12-01

One targeted defect was fixed: the operator research API rejected
provider-qualified model IDs (`openai:Qwen/Qwen3-8B`) that the TaskRun engine
accepts (PR #232, master `91642e6f`; focused regression added; required CI
green). No other code was changed in this acceptance round.

Real-provider work was executed against the isolated private evaluation
database (third-party-derived, rights unverified; the model received only
coverage/receipt metadata, never raw admission rows):

- Three representative research scopes were submitted by `operator` and
  approved by a distinct `admin` over the real HTTP API; spec SHA, approver and
  terminal state persisted in the private journal.
- Execution with the repo's optional Deep Agents SDK produced real model calls
  (Qwen/Qwen3-8B: ~178 s, 2993 input / 1801 output tokens on the retained
  diagnostic; Qwen/Qwen2.5-32B-Instruct: ~135 s, `ValueError` in the SDK).
  All runs ended `FAILED/unverified_research`: the engine returned
  `BLOCKED/unverified_finish` after one model message, with no verified SQL or
  sandbox tool receipt and no final report. The 1800-token output cap is the
  observed cause for Qwen3-8B; fixing it would require a second code round,
  which this task budget does not allow.
- The existing Context A/B framework was retried once with
  `GAOBAO_PROVIDER_TIMEOUT_SECONDS=120`; it again stopped at 3/8 cases with
  `provider_error_usage_unknown`. The only valid comparison remains the
  scripted stub (`evidence/context-ab-smoke`), which is explicitly not
  real-model token evidence.
- Provider usage is now observable in-process (tokens, cache hits, calls,
  latency) for chat, Judge and Deep Agents. Cost remains `NOT_MEASURED` as a
  bill: no verifiable provider price card exists by default, and when an
  operator supplies CNY rates the resulting value is a local estimate, not an
  invoice. No price was invented.

Verdict: engineering delivery **CONDITIONAL_PASS**; production acceptance
remains **HOLD**. Real Harness closure, real Context savings, billing
reconciliation and authorized admissions evidence are still open.

## Live repository status commands

From an authenticated Git checkout with `gh` installed:

```bash
git fetch origin --prune
git status --short
git branch -avv
gh repo view Xander-Xai/Gaobao-Advisor
gh pr list --repo Xander-Xai/Gaobao-Advisor --state open
gh issue list --repo Xander-Xai/Gaobao-Advisor --state open
gh run list --repo Xander-Xai/Gaobao-Advisor --limit 30
gh release list --repo Xander-Xai/Gaobao-Advisor
```

Use `gh run list --commit <sha>` and inspect required checks for the exact
candidate commit before merge. Do not force-push or rewrite published history.

Related entry points: [README](../README.md), [documentation index](README.md),
[architecture](architecture/README.md), [industrial release gates](architecture/industrial-release-contract.md).
