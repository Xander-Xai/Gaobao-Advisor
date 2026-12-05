# Product Capabilities and Architecture Boundaries

**Snapshot:** public `master` at `402deb444abdbdc1dfeaa820b6bcf676103f05eb` (v3.2.1) plus the 2026-12-05 v3.2.2 closeout patch; checked 2026-12-05. Historical evidence quotes below keep their original SHA/version.

**Purpose:** describe the shipped product architecture and distinguish code,
synthetic validation, external acceptance, and production readiness. The current
master documentation head is #210; that closeout is documentation-only. Runtime
and CI evidence below is pinned to the named implementation snapshot and its
exact Actions runs.

**Current worktree note (2026-12-04):** the research-default governance change
described below was merged as PR #250 (squash `1aa7b17`) into `master`; it was
not published as a release tag and does not change the production verdict. See
[PROJECT_STATUS.md](../PROJECT_STATUS.md) for the live ledger.

## Product purpose

Gaobao Advisor supports high-school admissions consultation, admissions-data
exploration, institution and major research, and decision support. It combines
deterministic business rules and SQL-backed facts with bounded model use in an
explicitly approved complex-research workflow.

Admission eligibility, policy constraints, numeric admissions facts, and source
citations must come from deterministic rules or verifiable data. Model prose,
conversation history, summaries, and user preferences cannot replace those
authoritative sources.

Career planning, employment outlook, and career-direction questions are valid
product capabilities. They use the product's career scene, knowledge content,
and available employment data; they are distinct from repository-maintenance
documentation.

The product does not currently accept a user's completed volunteer-choice plan
for a dedicated eligibility/risk audit. The management-only synthetic
decision-card endpoint and its eight-case benchmark exercise fictional fixtures
and deterministic SQL rules; they are not a user-facing plan-review workflow,
real admissions validation, or an admission recommendation. A future plan audit
requires an approved input schema, rule/source coverage, and output contract
before implementation.

## Runtime paths

### Normal consultation

The Vue application calls the Python FastAPI chat endpoint through the standard
Java Gateway/Nginx topology. Python owns chat/SSE, authorization, the
preparation-only LangGraph, deterministic SQL/RAG orchestration, final answer
checks, and persistence. Java Gateway routes requests and applies its catalog
boundary; Java Catalog provides bounded read-only catalogue queries. MySQL is
the standard data store, Redis supports throttling/worker coordination, and a
separate Python worker handles quality jobs.

Simple factual consultation remains on the deterministic chat path. SQL and
verified source identifiers are authoritative for admissions facts; RAG
provides cited explanatory material where available. Missing, stale, conflicting,
or out-of-scope evidence must remain visible and can require refusal or review.

### Approved complex research

The authorized research lifecycle is owned by one private TaskRun journal. In a
configured standard runtime it is available by default (2026-12-04 governance
change, currently in the `governance/research-default-20261204` worktree):

1. Public chat classifies each request into one of seven authoritative paths;
   only `DYNAMIC_RESEARCH` reaches the research form, and a RAG failure returns
   `REFUSE` rather than promoting the request.
2. `research_gate()` reports availability and explicit prerequisite reasons;
   a missing data reference, journal, model, pinned sandbox image, approval
   policy or credential never produces a fabricated result. The emergency stop
   disables requests and execution, and the industrial profile requires the
   master switch to be off.
3. A user explicitly submits a bounded structured research scope tied to the
   session owner and an immutable specification digest.
4. `research_authorization.py` deterministically auto-authorizes only low-risk
   scopes (authorized dataset, pinned image, approved model/policy,
   session-scoped owner, bounded scope, outbound fetch off, no privilege
   markers), recording `AUTO_AUTHORIZED` with approver `auto_policy:v1` in the
   same transaction; all other scopes remain `PENDING_APPROVAL` for a different
   administrator to approve that exact digest. No LLM grants permission.
5. A bounded in-process supervisor or an operator-invoked worker claims approved
   runs through the existing `execute_approved` path and invokes Deep Agents
   under the approved scope and budget.
6. Fixed SQL tools collect admissions history and plan evidence; the analysis
   sandbox receives only the approved captured projection.
7. The worker checks task-bound receipts, coverage, sandbox cleanup, and an
   independent deterministic aggregate before persisting a private report that
   names the authorized dataset reference.

The Chat classifier only offers the structured form. It does not extract
school/major IDs, create a TaskRun, authorize model spending, run SQL, or launch a
sandbox. Browser activity cannot directly approve or execute work: authorization
is decided by a server-side deterministic policy or an independent operator.
Expired paid tasks are not automatically replayed. The journal provides
single-host task durability, not distributed queue semantics or cross-process
graph resume. Authorization decisions are readable at
`GET /api/v1/chat/research-runs/{run_id}/authorization-audit`; capability state
is carried by `/options.capability`, SSE `research_intent.reasons` and the
dedicated verified `/capability` endpoint.

The Chat-to-report flow is default-on when configured but is **not**
production- or real-data-accepted. Issue
[#204](https://github.com/Xander-Xai/Gaobao-Advisor/issues/204) tracks authorized
non-production acceptance; Issues [#104](https://github.com/Xander-Xai/Gaobao-Advisor/issues/104)
and [#147](https://github.com/Xander-Xai/Gaobao-Advisor/issues/147) track
real-provider, independent-gold, data authorization, and external evaluation
requirements.

## Agent SDK and tools

Deep Agents is the complex-research engine; ordinary chat does not import or
run it as a second default engine. The Native Harness is retained as a bounded
synthetic comparison baseline. The SDK receives a narrow set of typed tools
for an already approved task. Admissions rows are queried by fixed,
parameterized host-side SQL; arbitrary model-generated SQL, public shell,
unrestricted filesystem access, and user-profile access are not tools in the
admissions research agent.

Subagents are appropriate only where the independent research dimensions need
separate bounded work. Current history and enrollment-plan specialists use
fixed projections and return task-bound receipts. The host reconstructs and
validates final evidence; model-generated final prose is not accepted as an
evidence receipt.

External provider execution requires explicit task approval, a fixed model
identity, a configured key, and operator-controlled budget. No default CI job
spends external model funds. Provider-reported usage is not an independent
invoice or a hard billing cap.

## Analysis sandbox

The admissions analysis sandbox runs generated Python only against the
previously captured, bounded data projection. Its Docker baseline disables
networking, mounts inputs read-only, uses a non-root user, read-only root,
resource and output limits, timeout, and verified cleanup. The host independently
recomputes supported descriptive statistics and rejects mismatched output.

These controls and real-container synthetic tests are useful containment
evidence, not production multi-tenant sandbox certification. Do not expose
arbitrary public code execution or pass host credentials, Docker socket, user
home directories, or database credentials to generated code.

## Context, memory, and Skills

Current task state, verified SQL/tool receipts, recent dialogue, optional
compaction summaries, and explicitly opted-in cross-task preferences are
separate trust classes. Summaries are untrusted context; they do not establish
admissions facts, policy, permissions, approval, or citations. Current SQL/RAG
evidence and system instructions are not silently truncated to meet a context
budget. Compaction snapshots are session-bound, versioned, time-limited, and
encrypted where enabled by the configured local policy. Production privacy
acceptance for memory features remains separate.

Skills provide bounded methodology and safety guidance. Retrieved evidence and
Skill instructions remain distinct context channels. A Skill is not a source
of admissions facts and cannot extend tool permissions.

## Evaluation and optimization

The repository contains deterministic SQL-oracle evaluations, synthetic task
fixtures, TaskRun lifecycle checks, trace contracts, Context A/B tooling, and an
offline optimization-review gate. These support regression and controlled
experiments; they are not evidence of real admissions accuracy or measured
real-model quality. Objective facts and numeric values require independent SQL
or business-rule verification. Human review is required for explanation
quality and independently authored gold labels. LLM-as-Judge is not the sole
correctness oracle.

Optimization follows failure analysis, a bounded candidate change, paired
same-model regression, safety/quality gates, and human review. Holdout labels,
permissions, refusal requirements, and historical evidence must not be changed
to manufacture improvement. No Agent automatically modifies a production
prompt, tool grant, or gold standard.

## Deployment and release boundary

The standard local stack consists of Vue, Nginx, Java Gateway/Catalog, Python
FastAPI and worker, MySQL, and Redis. The implementation baseline at
`9eef17468933eff515b44321259fe4330fb3cbf9` passed Python tests, frontend quality,
MySQL/Redis integration, full synthetic Compose E2E, optional Deep Agents SDK
construction without provider calls, Docker sandbox checks, lint, security
audit, secret scan, and CodeQL.

CI uses synthetic data and does not establish real-data rights, real-provider
quality, user acceptance, privacy approval, public production readiness,
multi-host task durability, or a production SLA. The industrial Compose profile
is a release candidate with external authorization and deployment gates, not a
production approval. See the [industrial release contract](industrial-release-contract.md)
and current [architecture overview](README.md).

## Reference documents

- [Authorized admissions research TaskRun](../admissions-research-taskrun.md)
- [Authorized research evaluation contract](../validation/authorized-research-eval.md)
- [Current project status and acceptance ledger](../PROJECT_STATUS.md)
- [Java Gateway and Catalog responsibilities](../java-microservices.md)
- [Module responsibilities and engineering acceptance](module-responsibilities-and-acceptance.md)
