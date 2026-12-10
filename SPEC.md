# Gaobao Advisor — Current product and engineering specification

This specification describes the current application contract. Historical
acceptance snapshots and experiments belong under `docs/`; see
[`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) for current evidence and
external acceptance gaps.

## Product boundary

Gaobao Advisor is a Chinese Gaokao admissions consultation application. Its
default repository data is synthetic and cannot support actual student
decisions. Licensed or otherwise authorized real data must be supplied by the
operator and independently reviewed before use.

## User-visible capabilities

1. Multi-turn consultation through a deterministic LangGraph preparation flow,
   with structured admissions queries, optional knowledge retrieval and source
   / quality checks before a response is persisted and emitted by SSE.
2. Public browsing of school, major, historical admissions and plan data exposed
   by the read-only catalog and Python data API.
3. Administrator operations for data-quality review and asynchronous jobs.
4. A narrowly routed, structured complex-research request that is available by
   default in a runtime with the required configuration. Chat classifies each
   request into one of seven paths, but only `DYNAMIC_RESEARCH` changes
   scheduling: it bypasses the consultation graph and links to a form. The other
   six labels (`SQL_FACT`, `POLICY_RAG`, `PERSONALIZED_GRAPH`,
   `DETERMINISTIC_STAT`, `CLARIFY`, `REFUSE`) are observability/reason labels
   emitted by the same preparation graph, with refusal and clarification still
   governed by its deterministic gates. The user supplies scope, an
   authenticated session owns the run, and a deterministic server-side policy
   auto-authorizes only low-risk scopes while all other scopes require
   independent operator approval of the immutable request. An in-process
   supervisor or operator worker invokes Deep Agents on approved runs only. The
   report is private, records its authorized dataset reference, and contains
   validated aggregates, not generated admission probabilities.

The research request route is on by default in a standard configured runtime;
a missing data reference, journal, model, pinned sandbox image, approval policy
or model credential is reported as an explicit reason and never yields a
fabricated result. The emergency kill switch disables new requests and
execution immediately. The industrial profile requires
`ADMISSIONS_RESEARCH_ENABLED=false` and fails startup otherwise; production
remains unvalidated and on HOLD. Submitting a request does not itself call a
model or start a sandbox. Ordinary consultation remains separate from research
execution.

## Runtime architecture

- Vue 3 SPA for chat, data browsing and administration.
- Nginx as the HTTP entry point; Java Spring Gateway routes API traffic. Java
  Catalog serves bounded read-only `/api/v1/catalog/**` endpoints over a
  SELECT-only reader pool, and a separate admin admissions-import write path
  (`/api/v1/admin/admissions/import-batches/**`) uses a dedicated least-privilege
  writer pool for validation, review and transactional publish into
  `admission_scores`.
- FastAPI owns session authentication, chat/SSE, data and operator APIs.
- LangGraph is the deterministic consultation workflow. Optional LLM calls can
  draft ordinary consultation text when configured; evidence gates and
  deterministic fallbacks remain authoritative.
- MySQL stores application and admissions data; Redis supports rate limiting
  and the quality-job delivery path; a separate worker processes quality jobs.
- Complex research uses a seven-path request classifier, a capability gate with
  explicit prerequisite reasons, one private TaskRun journal, deterministic
  server-side low-risk auto-authorization with same-transaction audit rows,
  independent human approval for higher-risk scopes, a bounded in-process
  supervisor and operator worker/dispatcher on the single approved execution
  path, Deep Agents, fixed data tools, a restricted analysis sandbox where
  needed, independent evidence checks and a private report. It is not a
  distributed graph-resume or exactly-once side-effect contract.

The authoritative details are in [`docs/architecture/README.md`](docs/architecture/README.md)
and [`docs/admissions-research-taskrun.md`](docs/admissions-research-taskrun.md).

## Data, evidence and privacy rules

- SQL data and validated source receipts are authoritative for admissions
  facts. Conversation history, summaries and optional user preferences are
  lower-trust context and cannot override admissions evidence or approval.
- The checked-in sample dataset and corpus are synthetic. Missing or invalid
  required evidence must produce a bounded failure, review state or refusal,
  not fabricated results.
- Admissions import is write-side governance, not a second read model. Staged
  rows are invisible to the read catalog until a batch passes validation,
  review and an all-or-nothing publish; a published batch is the only import
  state that changes `admission_scores`.
- Session credentials are capability tokens scoped to an anonymous session;
  they do not establish an account or real-world identity.
- Cross-task preferences are explicit opt-in, separately revocable and
  unavailable by default. Production use is blocked pending privacy acceptance.
- Provider calls occur only when separately configured. Repository CI does not
  make paid provider calls.

See [`DATA_LICENSE.md`](DATA_LICENSE.md), [`PRIVACY.md`](PRIVACY.md) and
[`SECURITY.md`](SECURITY.md).

## Development and acceptance

- Python support begins at 3.10; CI currently tests Python 3.10 and 3.11.
- Frontend development and CI use Node.js 20 and the committed `npm` lockfile.
- Standard full-stack synthetic Compose uses Java Gateway/Catalog, MySQL,
  Redis, FastAPI and Worker. SQLite is limited to lightweight development,
  smoke tests and isolated research journals.
- Required local checks and CI lanes are described in
  [`CONTRIBUTING.md`](CONTRIBUTING.md) and the live workflow files under
  `.github/workflows/`.
- Merge status is not production approval. Real provider, licensed-data,
  independent-gold and operational/UAT acceptance remain separate gates.

## Version and API contract

The application version is `server.__version__` in `server/__init__.py` and is
checked against `pyproject.toml` and generated OpenAPI metadata. Public API
details are generated in `openapi.yaml` and `openapi.json`; update them through
the repository's existing generation check when API behavior changes. Research
authorization decisions are exposed by
`GET /api/v1/chat/research-runs/{run_id}/authorization-audit`; capability state
is included in `/options.capability` and SSE `research_intent.reasons`. The
dedicated `GET /api/v1/chat/research-runs/capability` endpoint is a verified
contract: anonymous callers receive only the enabled/ready booleans, and an
authenticated session additionally receives the explicit prerequisite reasons.

## Repository publication boundary

This repository is a public engineering reference implementation, not a personal career portfolio or job-search workspace.

- Public scope is limited to redistributable application code, architecture and API contracts, synthetic/demo data, reproducible engineering tests, and accurately qualified evaluation evidence.
- Private-career artifacts are outside this repository's scope: resumes/CVs, job applications, target-role or JD analysis, salary/recruiter records, interview question banks and answers, oral scripts, personal project narratives, and personal employment/contribution claims. Store them only in an Owner-approved private workspace.
- Restricted material must not be published: identifiable student/family records, private consultation conversations, non-public admissions datasets, operator credentials, employer/customer internal documents, or third-party data without documented redistribution rights.
- Mixed engineering and career material must be split. The public portion may retain independently verifiable technical facts, source/code references, test denominators, synthetic-data labels, and limitations; career framing and personal attribution remain private.
- Do not infer personal authorship, employment, job title, employer deployment, or individual contribution from repository history. Any public personal attribution requires explicit Owner approval of the exact wording and supporting evidence.
- Public metrics and historical evaluations must preserve their original denominator, dataset/model/code fingerprint, environment, negative results, and limitations. They must not be reframed or selectively edited to improve a resume or interview narrative.
- Pre-existing career-facing artifacts are legacy exposure, not precedent or permission for new publication. Inventory them and propose a separate Owner-approved remediation; do not silently delete files or rewrite public history.
- Removing a file in a later commit does not remove prior commits, tags, releases, pull-request diffs, caches, mirrors, or clones. History rewriting, force-push, tag/PR deletion, and cache-purge requests require separate explicit authorization, impact analysis, and a recovery plan.

The detailed coding-agent publication gate is maintained in [`AGENTS.md`](AGENTS.md). Do not create a second publication-policy ledger.
