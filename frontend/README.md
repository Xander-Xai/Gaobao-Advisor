# gaobao-advisor Frontend

Vue 3 SPA for the advisor: chat with structured recommendation cards, public
data explorer, profile/report views, and the administrator workbench.

## Stack

| Technology | Purpose |
|---|---|
| Vue 3 | Components and reactivity |
| Vite | Dev server and production build |
| Pinia | Chat, data-catalog, admin, scene and voice stores |
| Vue Router | `/`, `/data`, `/profile/:id`, `/report/:id`, `/admin` |
| Tailwind CSS | Styling |
| DOMPurify | Markdown/HTML sanitisation |
| Vitest + vue-tsc | Unit tests and TypeScript checks |

## Routes

| Route | View |
|---|---|
| `/` | Chat, structured card, profile side panel |
| `/data` | Data overview, school browser, score trend, plans |
| `/profile/:sessionId` | Persisted profile |
| `/report/:id` | Generated report |
| `/admin` | RBAC operations workbench |

## Data flow

```text
MessageInput -> chat store -> POST /api/v1/chat (SSE)
  -> token / slots / structured / sources / rag_status / research_intent / degraded / done
  -> incremental message rendering + structured card

ChatResearchRequest -> GET /api/v1/chat/research-runs/capability|options
  -> POST /api/v1/chat/research-runs (session-bound, idempotent)
  -> GET /api/v1/chat/research-runs/{run_id}/events (SSE progress)
  -> GET /api/v1/chat/research-runs/{run_id}/report (verified aggregate report)

DataView -> data store -> GET /api/v1/data/overview|filters|schools|trends
  -> server-side filtering/pagination -> cards, table, SVG trend chart
```

## Managed research (Web entry)

The chat view's “发起复杂院校研究” panel (`ChatResearchRequest`) is the Web
entry for the managed Deep Agents research harness.

- Research is default-on when configured: `ADMISSIONS_RESEARCH_ENABLED` and
  `ADMISSIONS_RESEARCH_USER_REQUESTS_ENABLED` default to `true`. Configuration
  still has to supply the authorized dataset reference, private journal,
  approved model, pinned sandbox image and approval policy; the capability is
  fail-closed otherwise. `ADMISSIONS_RESEARCH_EMERGENCY_STOP` is the kill
  switch.
- `GET /api/v1/chat/research-runs/capability` returns
  `{ enabled, execution_ready, reasons[] }`. `GET .../options` also returns a
  `capability` object. The UI explains a disabled master switch, emergency
  stop, and configured-but-not-execution-ready runtime (for example missing
  model credentials or sandbox) using server-provided reasons only; it never
  invents progress bars, progress or results.
- Submission creates a private TaskRun. Low-risk scopes may be auto-authorized
  by the server policy (`approved_by: "auto_policy:v1"`, status `APPROVED`,
  awaiting the authorized Worker); high-risk scopes stay `PENDING_APPROVAL`
  for independent operator approval. The browser never invokes a model or
  sandbox.
- The status panel renders server status and real progress stage, authorization
  source, failure code, authorized data source and the verified report text.
  The report is the only result shown and carries a
  `数据来源: 已授权数据集 <dataset_ref>` line; hidden model reasoning/CoT is not
  fetched or rendered.

The data explorer never hardcodes counts: every number comes from the backend
catalog response. Trends are rendered per subject type; the chart is an
in-repo SVG component, so no second charting framework is required.

## SSE events

| Event | Purpose |
|---|---|
| `slots` | Extracted profile fields |
| `emotion` | Emotion state used by the response strategy |
| `structured` | Structured recommendation card payload |
| `sources` | RAG citations (`chunk_id`, `source`) |
| `rag_status` | `NO_EVIDENCE` / `RAG_DISABLED` / `RAG_ERROR` |
| `token` | Streamed answer text |
| `degraded` | Explicit fallback notice |
| `research_intent` | Managed-research request detected; `enabled` plus `reasons[]` when disabled |
| `done` | Server session ID + HMAC capability token |

Research progress SSE (`GET /api/v1/chat/research-runs/{run_id}/events`) emits
`event: progress` frames with `{ run_id, status, stage, terminal, updated_at,
failure_code }`. Statuses are `PENDING_APPROVAL`, `APPROVED`, `RUNNING`,
`SUCCEEDED`, `NEEDS_REVIEW`, `FAILED`, `CANCELLED` and `EXPIRED`; the matching
stages are `awaiting_operator_approval`, `awaiting_authorized_worker`,
`deep_agents_execution`, `verified_report_ready`,
`partial_result_requires_review`, `execution_failed`, `cancelled` and
`expired_without_replay`. Expired or failed runs are never silently replayed.

## Development

```bash
npm ci
npm run dev       # http://localhost:3080
npm test -- --run # vue-tsc + Vitest
npm run build
```

Vite proxies `/api` and `/ws` to `http://127.0.0.1:8000` in development. To use
a different backend origin, set `VITE_API_BASE_URL` when starting the dev
server.
