# Dependency security record

This file is the auditable record of the runtime dependency policy of this
repository and of every known exception to it.

It is **not** a list of "things we would like to fix". Every entry states who
decided it, why, and what would close it.

---

## 1. Policy

| Set | File | What it is | Rule |
|---|---|---|---|
| **Runtime** | `requirements.txt` → `requirements.lock` | what the Docker image installs and what the public demo runs | **zero known vulnerabilities** — `pip-audit` must report "No known vulnerabilities found" |
| **Reviewed pins** | `requirements.lock.constraints` | the exact versions of the runtime set that were installed, tested and audited | changes only on purpose, never by a plain re-resolve |
| **Optional / legacy** | removed | the local operator dashboard (`legacy/admin.py`) and its dependency files were removed on 2026-12-27 (Option B), eliminating Streamlit and Pillow entirely | no optional legacy dependency set remains; no exception or ignore list is required. |

Regenerate the runtime lock with:

```bash
make lock        # uv pip compile requirements.txt -o requirements.lock \
                 #     --constraint requirements.lock.constraints
```

A plain `uv pip compile requirements.txt -o requirements.lock` (without the
constraints file) floats **54 packages** — `fastapi`, `starlette`, `sqlalchemy`,
`langchain-core`, `openai` and so on. That is a platform upgrade, not a
security fix, and it must not ride along behind a CVE reference. Use the
constraints file, change a pin there deliberately, and re-run the audit and the
tests.

---

## 2. 2026-10-21 — runtime set brought to zero known vulnerabilities

**Trigger.** `pip-audit` failed on `requirements.lock` with 9 advisories in 2
packages. The advisories were published after the last green `master` run, so
`master` failed the same gate before this change.

| Package | Before | Advisory | Fix | Action |
|---|---|---|---|---|
| `certifi` | 2026.5.20 | `PYSEC-2026-4320` — the release bundles an eSign root CA whose intermediate keys are compromised | 2026.10.19 | **bumped** (patch-level, `requests` only requires `certifi>=2023.5.7`) |
| `pillow` | 12.3.0 | `CVE-2026-112395`, `-112397`, `-112400`, `-112404`, `-112895`, `-112896`, `-112897`, `-112899` | 13.0.0 | **removed from the runtime set** (see below) |

### Why `pillow` was removed rather than upgraded

`pillow` was in the runtime set only through two dependencies, and neither one
is needed by the shipped code:

* `reportlab>=4.0` — **no module in this repository imports reportlab.** The
  report export renders HTML + SVG (`server/report/exporter.py`), not PDF. The
  dependency was simply unused.
* `streamlit>=1.30.0` — used only by the legacy operator dashboard
  (`legacy/admin.py`). It is not part of the API, the container or CI.

Upgrading `pillow` to 13.0.0 was not possible while either was present:

* every released Streamlit from 1.51.0 to 1.66.0 pins `pillow<13`;
* `pillow` 13.0.0 declares `requires_python >= 3.11`, so it cannot be
  installed on Python 3.10 at all.

Removing both dependencies removes `pillow` from the runtime set entirely, so
the runtime has **no** `pillow` rather than a "recent" `pillow`. That also
keeps the lock installable on the whole supported Python range.

### Result

`pip-audit --requirement requirements.lock` → **"No known vulnerabilities found"**.

### Verified impact

| Check | Result |
|---|---|
| Runtime lock diff | 25 packages removed, 0 added, 1 version changed (`certifi`) — every other pin byte-identical |
| Fresh install of the new lock | installs cleanly; `streamlit`/`pillow`/`reportlab` absent |
| `pip-audit` (CI-equivalent, full resolution) | No known vulnerabilities found |
| Test suite in a clean venv **without** streamlit/pillow/reportlab | 999 passed, 1 skipped, coverage 80.69% |
| API health with the new lock | `status: ok`, `data_profile: SYNTHETIC_DEMO`, RAG `RAG_ENABLED` (8 documents / 31 chunks / `integrity_ok: true`) |
| No-key RAG | `has_evidence: true`, 4 chunks, 2 citations |
| Chat SSE | 200 `text/event-stream`, events `emotion → structured → sources → degraded → token×7 → done`; session id server-issued, caller-supplied id ignored |
| Docker build + no-key container smoke | health / schools / RAG-evidence checks all pass |
| Image `site-packages` | 766 MB → 428 MB (−338 MB, −44%) |

### Removed packages (25)

`altair`, `blinker`, `cachetools`, `gitdb`, `gitpython`, `itsdangerous`,
`jinja2`, `jsonschema`, `jsonschema-specifications`, `markupsafe`, `narwhals`,
`pandas`, `pillow`, `protobuf`, `pyarrow`, `pydeck`, `python-dateutil`,
`referencing`, `reportlab`, `rpds-py`, `six`, `smmap`, `streamlit`, `toml`,
`watchdog`.

---

## 3. Exception register

### E-001 — `pillow` in the optional legacy admin dependency set — **CLOSED 2026-10-31 (SUPERSEDED 2026-12-27 by D-1 Option B removal)**

> Historical record: the optional legacy dashboard and `requirements-legacy-admin.{txt,lock}` were subsequently deleted on 2026-12-27 (see D-1 Option B below), so this lockfile no longer exists and is no longer audited in CI.

| Field | Value |
|---|---|
| Scope | Historical: `requirements-legacy-admin.lock` only (deleted 2026-12-27). **Not** in `requirements.lock`, **not** in the image, **not** in CI's test job. |
| Before | `pillow` 12.3.0 (pulled in by `streamlit==1.66.0`, which pinned `pillow<13`) |
| Resolution | `streamlit==1.66.1` permitted `pillow<14` and temporarily pinned **`pillow==13.0.0`**; superseded by full removal on 2026-12-27 (D-1 Option B). |
| Advisories closed | `CVE-2026-112395`, `-112397`, `-112400`, `-112404`, `-112895`, `-112896`, `-112897`, `-112899`, plus the later Pillow 12.3.0 advisories reported by `pip-audit` (31 total, fix version 13.0.0). |
| Enforcement | Historically audited `requirements-legacy-admin.lock` with **no ignore list** until its removal on 2026-12-27. |
| Python floor | Pillow 13 requires Python ≥ 3.11; the runtime/test matrix was subsequently raised to Python 3.11+ as well (see D-2 resolution). |
| Owner | repository maintainer |

The legacy set was optional and never installed by default or shipped in the
image; it was removed on 2026-12-27 under D-1 Option B.

---

## 4. Owner decisions

### D-1 — keep or delete the legacy Streamlit dashboard — **RESOLVED 2026-12-27: Option B (deleted)**

`legacy/admin.py` (operations dashboard) and the Streamlit renderers in
`legacy/onboarding.py` were the only remaining users of Streamlit. The
dashboard read `data/analytics.db` and `data/gaokao.db`, neither of which the
public demo creates — it generates `data/demo.db` — so in this repository it
had no data source and showed an empty dashboard.

On 2026-12-27 the Owner chose **Option B** and deleted the legacy dashboard:
`legacy/admin.py`, the Streamlit renderers in `legacy/onboarding.py`,
`.streamlit/`, and `requirements-legacy-admin.txt` / `.lock` were removed.
Deleting the legacy dashboard permanently removes `streamlit` and `pillow`
(closing `CVE-2026-137940`) without adding any ignore list. The runtime and
worker locks were already unaffected by that advisory chain.

### D-2 — Python 3.10 support — **RESOLVED 2026-12-14: minimum raised to Python 3.11**

`pillow` 13.0.0 and the `orjson`-free `langsmith`/`langgraph-sdk` releases
from section 5 require Python ≥ 3.11. The Owner decided on 2026-12-14 to raise
the minimum supported Python version to 3.11 rather than keep an unresolvable
Python 3.10 install path.

| Field | Value |
|---|---|
| Decision | Minimum supported Python raised from 3.10 to 3.11. |
| Updated declarations | `pyproject.toml` (`requires-python = ">=3.11"` and classifier), CI test matrix, `uv.lock`, and current README/Quick Start, CONTRIBUTING, TUTORIAL, SPEC and CONVENTIONS version statements. Historical dated reports retain their original Python 3.10 test records. |
| Lock outcome | `uv.lock` no longer carries the `python_full_version < '3.11'` fork (removes `orjson`, `backports-asyncio-runner`, `exceptiongroup`; unifies `numpy` and `pycparser`). `requirements.lock` and `requirements-research-worker.lock` remain `orjson`-free. |
| Residual | Python 3.10 source installs are no longer supported; `pyproject.toml` now rejects them instead of silently resolving a vulnerable `orjson`. |
| Owner | repository Owner |

---

## 5. 2026-12-14 — `orjson` removed from runtime and worker dependency sets

`pip-audit` reported PYSEC-2026-4403/4404/4405/4406 for `orjson`, with no fixed
release published. `orjson` was not imported by repository code; it entered as
a transitive dependency of `langsmith` and `langgraph-sdk`.

| Set | Before | After |
|---|---|---|
| Runtime (`requirements.lock`) | `langsmith==0.14.7`, `langgraph-sdk==0.4.6`, `orjson==3.11.9` | `langsmith==0.16.12`, `langgraph-sdk==0.4.17`, `meteorjson==3.13.0`, no `orjson` |
| Research Worker (`requirements-research-worker.lock`) | `langsmith==0.16.6`, `langgraph-sdk==0.4.14`, `orjson==3.13.0` | `langsmith==0.16.12`, `langgraph-sdk==0.4.17`, `meteorjson==3.13.0`, no `orjson` |

Both locks audit with no ignore list. The worker input floors
`langsmith>=0.16.11` and `langgraph-sdk>=0.4.16`, and CI's `security-audit` job
audits both locks. `meteorjson` is the Trail of Bits fork that patches the
affected `orjson` code paths.
