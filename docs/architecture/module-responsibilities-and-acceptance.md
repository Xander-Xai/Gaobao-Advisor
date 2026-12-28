# Module Responsibilities and Engineering Acceptance

**Snapshot:** public `master` at `22d2dc3f01b95cc0d8ae807d7b8673e865fcafae`, checked 2026-11-26.

**Status vocabulary:** `IMPLEMENTED` means source exists; `SCRIPTED_EVAL` means deterministic/fixture checks pass; `VERIFIED_LOCAL` means a specified local integration was exercised; `REAL_MODEL_VERIFIED` and `PRODUCTION_VERIFIED` require separate external evidence.

## Module responsibility ledger

| Module | Authoritative paths | Responsibility | Current evidence and boundary |
|---|---|---|---|
| Deterministic consultation | `server/routes/chat.py`, `server/graph/`, `server/services/` | Chat/SSE, profile and intent flow, SQL/RAG preparation, source and output checks | `SCRIPTED_EVAL`; synthetic data and CI do not establish real-world admissions accuracy |
| User volunteer-plan audit | No dedicated route or submitted-plan contract | Not currently a user-facing product capability | The admin synthetic decision-card path is a fictional regression/evaluation fixture only; do not present it as plan review |
| Approved complex research | `server/routes/chat_research_runs.py`, `server/routes/admissions_research_runs.py`, `server/agent/admissions_research_taskrun.py` | Owner-bound request, independent approval, private journal, worker claim/cancel/finalization, private report | Code and fixture lifecycle are integrated; external authorized acceptance remains open under #204 |
| Deep Agents research | `server/agent/admissions_deepagents.py`, `server/agent/deepagents_adapter.py` | The approved complex-research runtime and the isolated synthetic comparison adapter | SDK constructor and synthetic/fake execution are covered; provider quality and authorized real-data outcomes are not established |
| Admissions evidence | `server/services/admissions_lineage.py`, `server/agent/portfolio_sql_oracle.py`, `benchmarks/authorized_research_eval.py` | Source manifests, row lineage, bounded SQL evidence, independent aggregate/gold validation | Structural and synthetic checks exist; source rights and independent real-data labels remain external gates |
| Analysis sandbox | `server/agent/admissions_analysis_sandbox.py`, `server/agent/sandbox_runtime.py`, `Dockerfile.sandbox` | Restricted descriptive analysis of captured approved rows; independent result comparison and cleanup checks | Synthetic real-container checks exist; this is not public arbitrary-code execution or production multi-tenant certification |
| Context and memory | `server/agent/chat_context.py`, `session_compaction_store.py`, `context_policy.py`, `memory_manager.py`, `server/user_memory.py` | Bounded history, untrusted summaries, session snapshots, explicit owner-scoped preferences | Unit/integration and opt-in tests exist; provider savings and production privacy acceptance are not measured |
| Skills | `skills/`, `skills/service.py`, `server/graph/nodes/quality_nodes.py` | Select and place methodology/safety content without changing fact authority or permissions | Context-construction tests cover current paths; Skills are not factual evidence or tool grants |
| Evaluation and optimization | `benchmarks/`, `tests/test_authorized_research_eval.py`, `tests/test_harness_optimizer.py` | Independent task contracts, synthetic SQL oracle, trace checks, paired runs, review gate | CI evidence is synthetic or scripted; actual model/dataset/business evaluations are tracked separately by #104 and #147 |
| Java services and data | `java-services/`, `docker-compose.java.yml`, `docker-compose.industrial.yml` | Java Gateway, read-only Catalog (`gaobao_reader` pool), and admin admissions-import governance write path (`gaobao_writer` pool); MySQL/Redis are standard local stack dependencies | CI verifies synthetic/local integration; industrial TLS, real-data rights, external operational acceptance, and production SLO remain open |
| Vue research workbench | `frontend/src/views/ChatView.vue`, `frontend/src/components/chat/ChatResearchRequest.vue`, `frontend/src/components/admin/AdminAuthorizedResearchPanel.vue` | Explicit scope request, actual TaskRun status, approval and private result views | Frontend tests and CI pass; displayed lifecycle is not evidence that a real provider or approved dataset was used |

## Required invariants

1. Admissions rules, qualification, and numeric facts come from deterministic
   code or current verifiable records—not free-form model output, summary, or
   user preference.
2. The private approved research TaskRun is the only managed research
   lifecycle. Synthetic TaskRun storage and the Native Harness remain isolated
   regression/comparison assets.
3. Model use, external data use, and sandbox execution require explicit scope,
   authorization, and budget. No paid run is automatically replayed after an
   uncertain failure.
4. A successful report is bound to the approved task, source/evidence digests,
   verified coverage, independently recomputed analysis, and verified sandbox
   cleanup. Incomplete/conflicting evidence is visible and cannot be promoted
   to a recommendation.
5. Context summaries and cross-task preferences are lower-trust than current
   task state and verified evidence. Personal preferences require explicit
   opt-in, owner binding, and revocation.
6. Synthetic test results and provider-declared usage are reported as such;
   neither establishes licensed data, factual quality, payment, privacy
   acceptance, or production readiness.

## Repeatable no-cost acceptance

Run from the repository root after installing the documented development
dependencies and generating the synthetic database where needed:

```bash
python -m pytest tests/test_admissions_deepagents.py tests/test_chat_research_runs.py tests/test_authorized_research_eval.py -q --no-cov -o addopts=''
python -m pytest tests/test_admissions_analysis_sandbox.py tests/test_admissions_research_taskrun.py -q --no-cov -o addopts=''
python -m pytest tests/test_chat_context_compaction.py tests/test_session_compaction_snapshot.py tests/test_cross_task_user_memory.py -q --no-cov -o addopts=''
python -m benchmarks.authorized_research_eval --help
python -m benchmarks.decision_card_business_eval --out /tmp/gaobao-business-baseline.json
```

The benchmark command above is the deterministic synthetic baseline. A model
run requires a separate explicit provider/model/budget authorization and must
use a distinct output path. The private real-data research evaluator requires
independently authored labels and private receipts; it does not call a model.

## Runtime ownership, compatibility and deployment profiles (2026-12-02)

The authoritative runtime owners are:

| Capability | Authoritative location |
|---|---|
| Public consultation (HTTP/SSE) | `server/routes/chat.py` → `get_chat_preparation_graph()` |
| Deterministic data/evidence gates | `server/graph/nodes/`, `server/services/data_catalog.py`, `server/services/rag.py` |
| Shared quality and hallucination library | `quality/` (must not import `server/`) |
| Server-side answer orchestration | `server/quality/` (depends on `quality/`) |
| Complex admissions research | `server/agent/admissions_deepagents.py` and the managed TaskRun lifecycle |
| Java ingress | `java-services/gateway/` |
| Java deterministic read/write boundary | `java-services/catalog/` (read-only `gaobao_reader` pool for admissions history/majors/provenance + dedicated `gaobao_writer` pool for admin import-validate-review-publish) |
| Schema and migrations | `db/models.py` + `migrations/versions/` (one Alembic owner; Java never writes DDL) |
| Synthetic corpus | `knowledge/synthetic_demo/` |
| Evaluation | `benchmarks/` |
| SPA | `frontend/` |

Compatibility surfaces:

- `legacy/gaokao_data.py` and `legacy/utils.py` remain **active** SQL/helper
  adapters imported by `server/` and tests. The historical Streamlit dashboard
  (`legacy/admin.py`, `.streamlit/`, `requirements-legacy-admin.*`) and dead
  `legacy/agent.py` were removed in PRs `#281` and `#283`.
- `legacy/h5/` is the archived static mobile demo with no runtime consumer.
- Removed in this round: root `agent.py`, `gaokao_data.py`, `ratelimit.py` and
  `kb_retriever.py` re-export shims. Remaining scripts import
  `server.services.kb_retriever` directly.
- `docker-compose.prod.yml` remains the legacy production-auth smoke topology
  used by `scripts/verify_prod_compose_env.sh`, `scripts/deploy_monitoring.sh`
  and `scripts/setup_ssl.sh`; it is not the industrial release topology.

Deployment/ingress profiles:

| File | Purpose |
|---|---|
| `docker-compose.yml` | SQLite development/demo base |
| `docker-compose.full.yml` | MySQL + Redis + worker persistence overlay |
| `docker-compose.java.yml` | Java Gateway/Catalog overlay and least-privilege reader bootstrap |
| `docker-compose.monitoring.yml` | Prometheus/Grafana/Loki |
| `docker-compose.industrial.yml` | Gated industrial candidate with external MySQL/Redis and TLS ingress |
| `docker-compose.prod.yml` | Legacy production-auth smoke |
| `nginx.conf` / `nginx.demo.conf` / `deploy/java/nginx.conf` / `frontend/nginx.conf` | TLS entry / HTTP demo / Java overlay ingress / static SPA server |

Dependency direction: `frontend` → Gateway → (Catalog or FastAPI); FastAPI →
graph → services → db/quality/corpus; `quality/` is standalone and does not
import `server/`; Java Catalog reads MySQL over a `SELECT`-only reader pool and
only writes `admission_scores` through its dedicated least-privilege admin
import publish pool (never runs DDL migrations or calls a model).

## External acceptance gates

| Gate | Required evidence | Tracking |
|---|---|---|
| Authorized Chat-to-report flow | Authorized non-production dataset/version, independent operator approval, approved provider/model and spend cap, actual terminal TaskRun, report/source verification, cancellation/error and session-isolation checks | [#204](https://github.com/Xander-Xai/Gaobao-Advisor/issues/204) |
| Real-provider business evaluation | Frozen reviewed task set, complete success/failure denominator, model identity, tool correctness, independent SQL/rule oracle, citations, latency, provider usage and cost | [#104](https://github.com/Xander-Xai/Gaobao-Advisor/issues/104) |
| Context/Skills/Memory evaluation and deployment acceptance | Same-model paired runs, frozen Holdout, safety/quality non-regression, authorized privacy review, operational restore/capacity checks, and user acceptance | [#147](https://github.com/Xander-Xai/Gaobao-Advisor/issues/147) |

If an authorization, independent reviewer, dataset, provider budget, or target
environment is unavailable, record the gate as `BLOCKED` or `NOT_MEASURED`; do
not replace the required evidence with a scripted controller, synthetic fixture,
or LLM-as-Judge score.

## Related architecture and implementation

- [Product capabilities and architecture boundaries](product-capabilities-and-boundaries.md)
- [Current architecture](README.md)
- [Current project status and acceptance ledger](../PROJECT_STATUS.md)
- [Private research lifecycle](../admissions-research-taskrun.md)
- [Research evaluation contract](../validation/authorized-research-eval.md)
- [Harness and business acceptance snapshot, 2026-11-26](../validation/harness-business-acceptance-20261126.md)
