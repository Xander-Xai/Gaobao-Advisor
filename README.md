# Gaobao Advisor（高报）

Evidence-grounded AI advisor and governed research agent for Chinese college-admissions counseling.

[![CI](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml/badge.svg?branch=master)](https://github.com/Xander-Xai/Gaobao-Advisor/actions/workflows/codeql.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[Quick Start](#quick-start) · [Architecture](#architecture) · [Routing](#routing) · [Documentation](#documentation) · [Contributing](CONTRIBUTING.md)

> **Synthetic demo data only.** Bundled admissions data and knowledge corpus are synthetic and must not be used for real admissions decisions. Production status: **HOLD** — see [Project Status](docs/PROJECT_STATUS.md).

## Demo

| Chat & recommendations | Data explorer | School trends |
|---|---|---|
| ![Chat](docs/images/chat-recommendation.png) | ![Data](docs/images/data-overview.png) | ![Trend](docs/images/school-trend.png) |

Runs without any model API key; see [Quick Start](#quick-start).

## What it does

- **Deterministic-first consultation** — admissions facts come from SQL, policy answers come from cited retrieval, and an evidence gate rejects unsupported model drafts.
- **Semantic request routing** — TypeSafe Jev is the default first-pass classifier when `TYPESAFE_API_KEY` is configured; a deterministic seven-path classifier is the fallback and owns all hard gates.
- **Governed complex research** — explicit structured requests pass through capability and authorization checks before a bounded Deep Agents + sandbox run produces a private, verified report.
- **Production plumbing** — FastAPI + LangGraph, Vue 3, Java Gateway/Catalog, MySQL, Redis, shared LLM governor, and a one-command Compose demo.

## Architecture

```mermaid
flowchart LR
    User[User] --> Nginx[Nginx]
    Nginx --> Vue[Vue 3 SPA]
    Nginx --> Gateway[Java Gateway]
    Gateway --> API[FastAPI]
    API --> Route["classify_chat_request<br/>Jev → deterministic fallback"]
    Route -->|consultation| Graph[LangGraph<br/>SQL + RAG → Evidence Gate → SSE]
    Route -->|research| Research[Structured form<br/>approval → Deep Agents + Sandbox → verified report]
    API --> MySQL[(MySQL)]
    API --> Redis[(Redis)]
```

Detailed topology, module ownership and boundaries: [Architecture](docs/architecture/README.md).

### Routing

`POST /api/v1/chat` classifies each message into one of seven routes:
`SQL_FACT`, `POLICY_RAG`, `PERSONALIZED_GRAPH`, `DETERMINISTIC_STAT`,
`DYNAMIC_RESEARCH`, `CLARIFY`, `REFUSE`. Only `DYNAMIC_RESEARCH` changes
scheduling (research entry); the other six run the deterministic consultation graph.

When `TYPESAFE_API_KEY` is configured, Jev classifies every eligible message
first (`Choice` + `Noul` + `Score`, code-owned confidence gates). Timeouts,
errors, low confidence, quota/budget denial or an open circuit breaker fall back
to the deterministic classifier. `REFUSE` / `CLARIFY`, RAG evidence requirements,
the research gate and authorization lifecycle cannot be overridden by the model.
Set `GAOBAO_ROUTING_JEV_ENABLED=false` to disable Jev; it is always disabled in
the industrial profile and without a key.

Design, request contract, failure matrix, observability and rollback:
[Semantic Request Routing](docs/architecture/jev-routing.md) · [ADR-011](docs/superpowers/adr/ADR-011-default-jev-semantic-routing.md).

## Quick Start

### Docker Compose demo

Requires Python 3.11+, Docker Engine and Docker Compose v2.24+. Synthetic data,
no API keys required.

```bash
git clone https://github.com/Xander-Xai/Gaobao-Advisor.git
cd Gaobao-Advisor
python -m pip install -e .
GAOBAO_ADMIN_PASSWORD='choose-a-strong-password' python scripts/setup_full_env.py
python scripts/compose_standard.py --project-name gaobao-demo up --build -d
curl -fsS http://localhost/api/v1/health
```

Open <http://localhost> (app), <http://localhost/data> (data explorer),
<http://localhost/admin> (operations), or `/docs` (OpenAPI).
Stop with `python scripts/compose_standard.py --project-name gaobao-demo down`.

### Local development

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m scripts.seed_demo_data --db data/demo.db --reset
export DATABASE_URL=sqlite:///data/demo.db
uvicorn server.main:app --reload
```

Frontend, in a second terminal:

```bash
cd frontend && npm ci && npm run dev
```

Optional model keys (`LLM_API_KEY`, `TYPESAFE_API_KEY`, `RESEARCH_LLM_*`) are
read from the environment / `.env`; see [`.env.example`](.env.example). Never
commit keys or paste them into logs, screenshots or issue reports.

### Tests

```bash
python -m pytest tests/ --tb=short -q
cd frontend && npm test -- --run
```

## Repository layout

| Path | Responsibility |
|---|---|
| `server/` | FastAPI, LangGraph consultation, research lifecycle, evidence gate, routing, observability |
| `java-services/` | Gateway and read-only Catalog / import governance |
| `frontend/` | Vue 3 + Vite app (chat, data explorer, operations) |
| `db/` `migrations/` | Data models and Alembic migrations |
| `tests/` `benchmarks/` | Regression tests and evaluation harnesses |
| `docs/` | Architecture, ADRs, operations, evaluation evidence and governance |

## Documentation

- [Documentation index](docs/README.md)
- [Architecture](docs/architecture/README.md) · [Routing design](docs/architecture/jev-routing.md) · [ADRs](docs/superpowers/adr/)
- [Project status](docs/PROJECT_STATUS.md) · [Evaluation index](docs/evaluation/INDEX.md)
- [Tutorial](TUTORIAL.md) · [FAQ / Troubleshooting](docs/FAQ-TROUBLESHOOTING.md)
- [API](openapi.yaml) · [Contributing](CONTRIBUTING.md)
- [Privacy](PRIVACY.md) · [Security](SECURITY.md) · [Data license](DATA_LICENSE.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

## License

Code is licensed under the [MIT License](LICENSE). Bundled demo data and corpus
are synthetic; imported or historical third-party data is not granted
redistribution rights (see [DATA_LICENSE.md](DATA_LICENSE.md)). Production
acceptance remains **HOLD**.
