# Approved admissions research TaskRun (operator-only)

The synthetic journal is an isolated evaluation fixture, not a second business research runtime. The private business journal is the sole managed authority for approved business research and accepts an explicitly authorized data reference and immutable model/image/scope. This separation is deliberate: the synthetic read-only recovery policy permits bounded replay, while approved paid research must never automatically replay. Do not merge their storage or expose the synthetic engine as a production fallback. Both stores now reject the other schema under a SQLite write transaction, even if environment variables are missing; a configured private journal path is reserved before synthetic initialization. The business dispatch layer invokes the same journal claim/execute path rather than creating another lifecycle.

## Chat-submitted requests (default-on when configured)

The Chat page has an explicit structured form backed by
`POST /api/v1/chat/research-runs`, `GET /{run_id}`, `GET /{run_id}/events`,
`POST /{run_id}/cancel`, `GET /{run_id}/report` and
`GET /{run_id}/authorization-audit`. Capability state is included in `/options`
and SSE `research_intent.reasons`, so the form can show missing prerequisites
without generating progress or a result; the dedicated `GET /capability`
endpoint reports `enabled`, `execution_ready` and the explicit prerequisite
reasons. It uses the
current chat session's existing Bearer capability; the journal owner is a
`session_` + SHA-256-derived identifier, not a user-supplied owner. The submitted
scope is limited to two school IDs, one major ID, province, subject type, batch
and at most five continuous years. The service supplies the configured
dataset/model/image and authorization reference; those values are not
caller-controlled. `GET /options` uses that same session proof to search the
configured catalog for school and major IDs; synthetic-demo schools are
excluded. The form does not ask users to guess database identifiers. The status
view shows the approver and the authorized dataset reference; aggregate reports
state `数据来源: 已授权数据集 <dataset_ref>`.

The route is **default-on in a configured standard runtime**:
`ADMISSIONS_RESEARCH_ENABLED` (master switch) and
`ADMISSIONS_RESEARCH_USER_REQUESTS_ENABLED` (user entry) both default to
`true`; `ADMISSIONS_RESEARCH_EMERGENCY_STOP` defaults to `false` and stops new
requests and in-flight execution at the next lease guard when set; an in-flight
provider call itself is not interrupted. Auto-authorization is additionally
bounded by `ADMISSIONS_RESEARCH_AUTO_DAILY_LIMIT` (default 2 per session owner
per 24 hours). `research_gate()` checks these switches plus
`ADMISSIONS_RESEARCH_DATASET_REF`, `ADMISSIONS_RESEARCH_JOURNAL`,
`ADMISSIONS_RESEARCH_MODEL_ID`, `ADMISSIONS_RESEARCH_IMAGE_ID` (a pinned
`sha256:` digest) and `ADMISSIONS_RESEARCH_APPROVAL_REF`; a missing or invalid
value yields explicit reasons in the API/Web UI, never a fabricated research
result. `research_execution_readiness()` additionally requires the model
credential before any paid execution. Keep the journal in the existing
worker-owned private directory (0700). The approval reference is a deployment
setting and must be independently checked by the reviewing operator; its
presence alone does not prove data rights. The industrial profile requires
`ADMISSIONS_RESEARCH_ENABLED=false` at startup and fails validation otherwise.

Submission is idempotent by session and request key and does not call the
provider or start a sandbox. A deterministic server-side policy
(`server/agent/research_authorization.py`, no LLM involvement) may
auto-authorize a frozen, low-risk scope when **all** of these hold:
auto-authorization is enabled (default `true`), no emergency stop,
`ENABLE_OUTBOUND_FETCH=false`, a session-scoped owner, the dataset reference
matches the configured authorized reference, the sandbox image is the
configured pinned digest, the model ID and approval reference match
configuration and the provider identity still matches, the scope has exactly
two schools with `year_to - year_from <= 4` (at most five continuous years), and the spec carries no
admin/role/privilege/write/shell markers. The journal then stores state
`APPROVED`, approver `auto_policy:v1` and an `AUTO_AUTHORIZED` audit row. Any
failed condition leaves the run `PENDING_APPROVAL` with
`HUMAN_APPROVAL_REQUIRED` plus machine-readable reasons; a distinct authorized
admin then approves the immutable spec via the existing maker-checker path and
records `HUMAN_APPROVED`. Every decision is written to
`research_authorization_audit` in the same transaction as the run creation or
human approval, and is readable through `GET /{run_id}/authorization-audit`.

The in-process supervisor (`server/agent/research_supervisor.py`, gated by
`ADMISSIONS_RESEARCH_WORKER_ENABLED`, default `true`, batch 1, bounded to 1–3
per poll) consumes only approved runs through the trusted `execute_approved`
path after full execution readiness. It preserves the existing journal lease,
fencing, timeout, expiry and container cleanup; it never creates tasks or calls
a model itself. The operator workbench still lists pending items and the
operator CLI/dispatcher remain available for explicitly controlled runs. The
browser's SSE stream projects actual journal states (approval, worker wait,
running, terminal), without invented percent progress. Cancellation, private
report access, fail-closed verification and no automatic paid replay use the
same TaskRun lifecycle. Ordinary `/chat` answers stay deterministic and the
seven-path classifier only offers the structured form for `DYNAMIC_RESEARCH`;
RAG failure routes to `REFUSE`, never to research. This is a default-on request
path when configured, not production authorization, real-model evaluation,
real-data acceptance or production deployment.

The default Deep Agents graph uses LangGraph `InMemorySaver`; it does not
provide cross-process restoration of model-graph state. The private TaskRun
journal persists request, approval, lease and terminal business state, but is
not a promise that an interrupted model graph resumes at its prior internal
step. Expired paid runs are not automatically replayed. No additional graph
checkpoint runtime is part of the current product contract.

This research workflow compares bounded historical evidence and returns a
verified private research report; it does not accept or audit a complete user
volunteer-choice plan. The separate synthetic decision-card experiment is not
a substitute for that missing product workflow.

The fixed worker SQL projection joins the school registry and excludes rows
whose school is marked `SYNTHETIC_DEMO_DATA`. This guard runs again in the
worker's pre-model admission-history read, so a caller that forges synthetic
IDs cannot turn demo rows into a report or provider request; an empty approved
cohort returns the existing deterministic `no_admission_history` refusal.

The operator API creates and inspects the run; low-risk runs are auto-approved
by the server policy, while all other requests require a different admin to
approve the exact digest. Only the in-process supervisor or an operator-invoked
worker can spend model tokens or start a sandbox. No browser click directly
triggers a model call.
When `ADMISSIONS_RESEARCH_ENABLED=true` (the default), the legacy standalone
`admissions_deepagents` CLI refuses execution before opening output or calling
a provider. Managed operators must use the approved journal worker, the
in-process supervisor or the dispatcher below; these remain operator-controlled
entry points for approved runs. The standalone CLI remains an explicitly
authorized offline validation path only when managed research is disabled; it
is not a second managed lifecycle or a production fallback.

Configure ADMISSIONS_RESEARCH_ENABLED=true, ADMISSIONS_RESEARCH_DATASET_REF
(an operator-approved identifier; not independently verified provenance),
ADMISSIONS_RESEARCH_JOURNAL (absolute SQLite path in a worker-owned 0700
directory), DATABASE_URL (authorized data source), the research model and
immutable local Docker image. The default research preset is
`RESEARCH_LLM_PROVIDER=minimax-m3-flash` (`MiniMax-M3.1-Flash`) with
`MINIMAX_API_KEY`; legacy providers require an explicit provider choice. Keep
credentials and private data outside Git. API routes:
POST /api/v1/admin/admissions-research/runs, GET /runs/{id},
POST /runs/{id}/approve (spec_sha256), POST /runs/{id}/cancel under the same
prefix. Maker cannot approve their own run. Worker:

```bash
python -m server.agent.admissions_research_taskrun --run-id research_<id> --authorize-model-call
```

The isolated worker image uses `Dockerfile.research-worker` and the pinned,
hash-checked `requirements-research-worker.lock`, which includes
`redis==8.1.0`; it is separate from the API image because the approved engine
needs Python >= 3.11 and newer LangChain packages. It runs the same module,
journal and approval path. To join the API's shared governor quota, the worker
environment file must use the same `REDIS_URL` and
`GAOBAO_LLM_GOVERNOR_BACKEND=redis`; the namespace
`gaobao:llm:v1:<provider>:{rpm,tpm,conc}` is fixed by the provider label, so no
separate namespace is configured. With `GAOBAO_LLM_GOVERNOR_FAILURE_MODE=fail_closed`
the worker refuses admission rather than silently using a local limiter when
Redis is unavailable:

```bash
docker run --rm --env-file /private/worker.env \
  -v /private/journal:/journal -v /var/run/docker.sock:/var/run/docker.sock \
  gaobao-research-worker:local -m server.agent.admissions_research_taskrun \
  --run-id research_<id> --authorize-model-call
```

Set `ADMISSIONS_RESEARCH_CATALOG_URL` to the Java Catalog origin to make the
history dimension read the Java read-only API. The adapter rejects missing,
oversized, paginated, synthetic, or SQL-mismatched rows; it never silently falls
back to a second calculation.

Worker checks lease before every model step and before/after SQL and sandbox
execution. Cancellation stops future actions and publication, not an already
in-flight provider call. Expired leases are not automatically replayed.
When both fixed receipts exist (and the sandbox analysis is verified when
required), the Host may finalize the deterministic `submit_research` contract
step; the report records `host_finalized_submission`. A repeated deterministic
delegation returns the same receipt and records `repeated_delegations` instead
of aborting the run. Set `GAOBAO_LLM_REQUEST_LOG` to an absolute private path to
record metadata-only model calls (model, usage, latency, status); prompts,
completions and credentials are never written.
The journal retains coverage, verified aggregate and hashes, not raw SQL rows
or provider secrets. This is a private local operator workflow, not anonymous
chat, distributed queue, hard process cancellation or production deployment.
Admin RBAC and actual source authorization are deployment requirements.
Fixture tests do not constitute real-data or paid-provider acceptance. The enrollment-plan projection has subject requirements but no explicit subject-stream column; coverage is not proof of selection eligibility.

The worker independently recomputes descriptive statistics from the captured SQL
history, checks the sandbox input digest, immutable image and cleanup flag, and
recomputes coverage before publishing. Before accepting a successful aggregate, the worker also checks the SDK report schema, inner task identity and both delegation receipts against exact scope and rows. An entirely empty history cohort cannot enter the descriptive sandbox: the runner returns a deterministic refusal before model invocation, and the worker repeats the scoped SQL read before persisting `FAILED` / `no_admission_history`. This produces no report, and other failures remain unclassified. Independently labeled gold may credit only that specific refusal in the managed evaluator. A verified aggregate is available as a
private no-store text response from GET /runs/{id}/report, using the same
owner/admin access rule as run inspection. Failed, expired or cancelled runs
cannot produce a report. No raw rows, personal data, or approval reference are
included. This is not a browser UI or a production/provider acceptance result.

A failed sandbox program may be repaired once by the Deep Agents planner when
the error is execution_failed, invalid_analysis_output or oracle_mismatch and
container cleanup was verified. The retry uses the same captured SQL snapshot,
image and task lease. Timeout, isolation/cleanup failure, exhausted budget or
successful execution cannot trigger a retry. The model sees only the fixed
error code and retry eligibility; the receipt records attempts. This is bounded
reflection, not unrestricted replanning or automatic paid task replay.

The manual worker and dispatcher share a single-host exclusive execution slot
for each private journal. Lock contention returns ResearchConflict before claim
and no provider call is made. A cancelled run holds the slot until its local
runner exits; a worker crash releases the OS lock but does not requeue that run.
Use one canonical journal on local disk; distributed workers and provider-wide
budget accounting require separate deployment controls.

Private journal files must have exactly one filesystem link at initialization,
transaction entry and worker-slot acquisition. This prevents accidental hard-link
aliases from creating distinct lock pathnames for one journal. The worker-owned
0700 parent remains part of the trust boundary; this is not protection against a
malicious process with the same OS identity.
