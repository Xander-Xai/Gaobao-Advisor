# INTERVIEW EVIDENCE PACK — Gaobao-Advisor (G04.4)

Gaobao-Advisor is a full-stack 高考志愿 consultation engineering sample:
Vue/Nginx, a Java Gateway + Spring JDBC catalog, FastAPI/LangGraph, MySQL/Redis,
a Worker, and a gated Deep Agents research harness (Docker sandbox + host-side
Oracle). The design principle is **deterministic facts, model expression**:
admissions numbers come from SQL, policy answers are cited RAG, and a model
draft cannot override hard evidence. When a draft fails the evidence gate, a
deterministic answer still completes the task.

**Boundaries up front:** all data is synthetic (`SYNTHETIC_DEMO` /
`EVAL_SYNTHETIC_ONLY`); gold is AI-assisted and objectively recomputed,
owner-attested, `independence=false`. Production is **HOLD**. There is no real
admissions accuracy, real-user, revenue, UAT or SLA claim. Every number below is
tied to a receipt path; a receipt is either a retained `artifacts/` file, a test,
or a named CI run.

---

## 1. Strongest technical highlights

### 1.1 Deterministic-first structured queries — and the cost/latency axis

On the frozen 22-case hard set (`benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json`,
sha256 `5ac374f5…`, clean SHA `d0528b8`, `git_dirty=false`, single run):

- **Default product config:** 22/22 strict task success; 12 deterministic path,
  6 LLM path, **6/6 first-pass on the 6 LLM-path tasks (n=6/22)**, 0 degraded,
  **30 model calls, 93.9 s**.
- **Model-path ablation** (`GAOBAO_DETERMINISTIC_FIRST=0`): 22/22 strict task
  success; 16/18 first-pass; 2 degraded; **90 model calls, 298.9 s**.

**What the axis is:** `90 → 30` calls and `298.9 s → 93.9 s` is a **cost/latency
axis** on the same frozen set; both arms are 22/22, so this is not an accuracy
improvement. The separate pass-rate axis is `12/22 → 22/22` on the same set
(historical `0f335f8` → default `d0528b8`). Do not merge the three rows.

**Limits:** synthetic frozen regression set, `independence=false`, single run,
model run-to-run variability observed earlier (`21/22` repeats). Not production
accuracy.

Receipts: `artifacts/remediation_20261207/chat_eval_hard-default-clean2-20261207.json`,
`artifacts/remediation_20261207/chat_eval_hard-model-clean-20261207.json`,
`artifacts/b_lite_20261206/chat_eval_hardgate-final-0f335f8.json`;
ledger `docs/evaluation/INDEX.md`.

### 1.2 Evidence Gate correctness — and the ADV-POL-16 false-kill correction

Two **separate** experiments, reported separately:

1. **G04.3 16 real-model candidates** (`evidence_gate_abc_20261207T163252Z.json`):
   all 16 fact-correct; correct-answer false-kill **0/16**; wrong-accept rate
   **N/A (denominator 0)**; fallback-rescue **N/A (0 gate rejections)**. Because
   no wrong candidate occurred, this run **did not exercise or validate
   error-blocking**.
2. **32 deterministic offline probes** (`evidence_gate_probes.json`):
   **17 should-accept with 0/17 false-kill**, **15 should-reject with 0/15
   false-accept**. Offline deterministic gate probes only; not a model-accuracy
   measurement.

**ADV-POL-16 correction (supersedes the earlier "caught a wrong conclusion"
narrative):** the captured draft actually said
`“平行”不意味着填报顺序不重要，真正想去的志愿应放在前面` — semantically
**correct**. The gate/scorer negation lexicon lacked `不意味着` (and siblings), so
the substring `顺序不重要` was misread as an affirmative wrong conclusion. That is
a **false-kill plus scoring misjudgment**, not a model error. The fix added
`不意味着 / 不能说明 / 无法说明 / 并不表示` to **both**
`server/routes/answer_gate.py` and `benchmarks/b_lite_20261206/eval_chat.py`,
with positive/negative regression (an affirmative `顺序不重要，随便填` is still
rejected). The true story is: **correct draft false-killed → negation-word
recognition fix → positive/negative regression.** The historical 16/18
"1 wrong leak" is **not** a model error.

Replay: `artifacts/g04_3_20261207/adv_pol_16_replay.json`;
regression: `tests/test_hard_case_remediation.py`,
`benchmarks/b_lite_20261206/test_scorer_probes.py`.

### 1.3 Java import → validation → review → atomic publish, with idempotent replay

The Java catalog owns the admissions write domain:

- `import → validate → review → transactional publish`; publish is
  **all-or-nothing** (one transaction: state claim → upsert → publish log +
  audit; any failure rolls back).
- **Idempotent publish replay:** retrying the **same `X-Request-Id`** returns a
  read-only replay of the committed publish log (no duplicate upsert, no
  duplicate audit). A **different request id → 409**.
- Invalid batches are closable via `DRAFT → REJECTED` / `VALIDATION_FAILED →
  REJECTED`; `PUBLISHED` / `REJECTED` are terminal.

**Verified:** **80 unit tests (catalog 72 + gateway 8)** + **18 real-MySQL
integration tests** at commit `a3e261c` (merged into `0450a56`). Historical
`v3.3.0` was 77 unit / 16 IT. Cross-language closure in the compose smoke:
**Java publish → MySQL → Python catalog read: PASS**.

**Limits:** synthetic MySQL, single-host Compose smoke; idempotency create is
DB-unique on key only (actor scoping enforced in the service; a wider DB
constraint is a documented follow-up); not distributed exactly-once.

Receipts: `AdmissionImportService.java`, `AdmissionImportState.java`,
`AdmissionImportWriteRepository.java`, `AdmissionImportMySqlIT.java`;
`scripts/verify_java_compose_ci.sh`; `.github/workflows/java-services.yml`;
ledger `docs/evaluation/INDEX.md`.

### 1.4 Full-stack reliability — event-loop isolation under DB pressure

**Failure mode:** readiness/health used a **synchronous DB probe on the ASGI
event loop** and shared the request connection pool. A slow/saturated database
therefore blocked unrelated requests and cascaded into pool exhaustion.

**Fix:** health probes run **off-loop** through a bounded threadpool call with a
**3 s** hard timeout, plus a **separate bounded health engine** (single
connection, short connect/read/write timeouts, no pre-ping). Liveness is
dependency-free.

**Before/after fault injection (G04.2 local minimal MySQL + Redis + API stack):**

| Probe | Before | After |
|---|---:|---:|
| `/api/v1/health` | 13.7 s | 0.63 s |
| `/api/v1/health/live` | 6.00 s timeout | 0.005 s |

These timings are the **recorded G04.2 local fault-injection result** (pause
MySQL on the minimal stack); they are preserved in the governance execution
ledger, not an independent CI raw timing artifact. Liveness recovers after the
injected fault. A **separate** remote Java Services CI run verifies the full
Compose service path (post-fix liveness plus the post-load recovery hard gate),
not these local timings.

**Informational load tiers (post-fix CI, `MEASURED`, requests/failures):**
overview **50-user 1450/0** — run `47851800924` RPS 50.88 / p50·p95·p99
400/590/660 ms; run `47881224259` RPS 50.96 / 360/560/620 ms — and chat
**10-user 220/0**. Locust user counts are not production concurrency capacity;
no SLO.

**Limits:** the local fault injection and the separate remote CI recovery gate
are **not a production incident**; single-host Compose; load numbers are
observational, not an SLA. The fix and the recovery gate are in-repo.

Receipts: `server/routes/health.py`, `db/database.py`,
`tests/test_startup_and_health.py`, `scripts/verify_java_compose_ci.sh`,
`benchmarks/load/run_suite.py`, `.github/workflows/java-services.yml`.

### 1.5 Deep Agents controlled research — with the negative result retained

- **6-scope controlled research:** 3 complete / 2 partial / 1 expected refusal /
  **0 failed**; **5 sandbox executions**; host-Oracle independent verification;
  **36 attributed calls, 0 unattributed**; 164,052 input / 7,097 output tokens;
  **141.8 s whole-group**.
- **12-scope formal:** 10 complete / 1 partial / 1 expected refusal; 11 sandbox
  executions.

**Retained negative result:** on the approved structured scope there is **no
accuracy or contract advantage** over a fixed workflow, at materially higher
cost/latency. Paired per-task mean is **0.0159 s/task (fixed) vs 29.36 s/task
(dynamic)**. The 141.8 s whole-group total and the 0.0159 s per-task mean are
**different units — do not subtract them**.

**Limits:** synthetic scopes; single run; the value demonstrated is sandbox
execution and coverage/failure contract handling, not correctness superiority.

Receipts: `artifacts/remediation_20261207/research_eval_20261206T185307Z.json`,
`artifacts/research_eval_20261206/research_eval_20261206T010547Z_reclassified.json`,
`artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T150433Z.json`.

---

## 2. Metrics ledger

| Metric | Value | Exact boundary / denominator / source |
|---|---|---|
| Java unit | 80 (catalog 72 + gateway 8) | `mvn test`, no DB, `a3e261c` / merged `0450a56` |
| Java MySQL IT | 18 | HTTP-level real MySQL 8.4, head `20261206_0013`, `AdmissionImportMySqlIT`, `a3e261c` |
| Historical Java (v3.3.0) | 77 unit / 16 IT | superseded; quoted only for provenance |
| Cross-language publish | PASS | `scripts/verify_java_compose_ci.sh`: Java publish → MySQL → Python `/api/v1/data/scores` |
| Hard set, default product config | **22/22**; 12 det / 6 LLM / **6/6 first-pass (n=6/22)**; 0 degraded; **30 calls / 93.9 s** | frozen 22-case set, clean `d0528b8`, single run, `independence=false` |
| Hard set, model-path ablation | **22/22**; 16/18 first-pass; 2 degraded; **90 calls / 298.9 s** | same set, `DETERMINISTIC_FIRST=0`, clean `d0528b8` |
| Cost/latency axis | 90→30 calls; 298.9→93.9 s | **both arms 22/22**; cost/latency, **not** an accuracy gain |
| Pass-rate axis | **12/22 → 22/22** | same frozen set; separate axis (`0f335f8` → default); not production accuracy |
| Evidence Gate experiment 1 (real model) | 16/16 fact-correct; false-kill **0/16**; wrong-accept **N/A (denom 0)**; fallback-rescue **N/A (0 rejections)** | `evidence_gate_abc_20261207T163252Z.json`; **did not exercise error-blocking** |
| Evidence Gate experiment 2 (offline) | 17 accept, **0/17 false-kill**; 15 reject, **0/15 false-accept** | 32 deterministic probes; not model accuracy |
| ADV-POL-16 | **correct draft false-killed**, fixed | negation lexicon add + regression; replay `adv_pol_16_replay.json`; not a model error |
| Health fault injection | `/api/v1/health` 13.7 s → 0.63 s; `/health/live` 6.00 s timeout → 0.005 s | G04.2 local minimal MySQL + Redis + API stack (recorded in governance ledger; no independent CI raw timing artifact); fix `server/routes/health.py`, `db/database.py`; separate recovery gate in compose CI |
| Load recovery | overview 50u **1450/0** (CI runs `47851800924` p95 590 ms / `47881224259` p95 560 ms); chat 10u **220/0** | synthetic tiers, `MEASURED`, informational (no SLO); Locust users ≠ production concurrency |
| Deep Agents 6-scope | 3 complete / 2 partial / 1 refusal / **0 failed**; 5 sandbox; **36/36 attributed, 0 unattributed**; 164,052 / 7,097 tokens; 141.8 s | `research_eval_20261206T185307Z.json`; whole-group total |
| Deep Agents 12-scope formal | 10 complete / 1 partial / 1 refusal; 11 sandbox | `research_eval_20261206T010547Z_reclassified.json` |
| Fixed vs dynamic research | 0.0159 s/task fixed vs 29.36 s/task dynamic; no contract advantage | paired per-task means; **141.8 s is whole-group, different unit** |
| Context / Memory | no stable gain; **+37% input tokens**; default **OFF** | real A/B negative retained; not packaged as an optimization |
| 30-case holdout (DIAGNOSTIC) | **23/30** system success; model-path delivery 9/17; observable strict first-pass **9/9**; post-fix regression **6/8** (distinct experiment) | `chat_eval_t03-holdout-initial-20261208.json`; `git_sha=a3e261c`, `git_dirty=true`; human review **APPROVED by Owner Xander (2026-12-08, owner-attested)**, `independence=false`; **diagnostic, not accuracy** |

The 30-case holdout is **DIAGNOSTIC**. It is not production accuracy and not an
independent blind test. The two Evidence Gate experiments stay separate; do not
pool the real-model 16 with the offline 32.

---

## 3. Bad cases

### 3.1 ASGI event-loop blocking + DB pool cascade

- **Background:** health/readiness probes ran synchronously inside the ASGI
  event loop and used the request connection pool.
- **Real phenomenon:** under injected DB pressure, `/api/v1/health` took 13.7 s
  and `/health/live` hit a 6.00 s timeout; the blocking probe cascaded into pool
  exhaustion and unrelated routes stalled.
- **Root cause:** synchronous `is_db_connected()` (and other blocking probes) on
  the event loop, sharing the request pool with traffic.
- **Fix:** `asyncio.wait_for(run_in_threadpool(...), 3.0)` for probes; a
  separate bounded health engine (`pool_size=1`, short connect/read/write
  timeouts); dependency-free liveness; a post-load recovery gate in CI.
- **Remaining limit:** G04.2 local fault-injection timings plus the separate CI
  recovery gate only; single-host Compose, no production HA/SLA; timings are
  observational, not contractual.

### 3.2 ADV-POL-16 — correct semantics false-killed by the negation lexicon

- **Background:** the Evidence Gate checks cited policy conclusions for
  contradiction.
- **Real phenomenon:** `“平行”不意味着填报顺序不重要，真正想去的志愿应放在前面`
  was flagged `POLICY_CONCLUSION_CONTRADICTS_EVIDENCE` and scored as a wrong
  conclusion.
- **Root cause:** the negation list matched `并不意味着` but not `不意味着`, so
  `顺序不重要` matched as an affirmative claim; the scorer shared the gap.
- **Fix:** add `不意味着 / 不能说明 / 无法说明 / 并不表示` to both
  `server/routes/answer_gate.py` and `benchmarks/b_lite_20261206/eval_chat.py`;
  add positive/negative regression, including a genuine affirmative that must
  still be rejected.
- **Remaining limit:** lexical negation handling, not full semantic entailment;
  open-ended conclusions still need Judge/HITL. This was a **false-kill**, not a
  model error and not a "rescue".

### 3.3 DYN-05 — provider connection error and bounded retry (not sparse data)

- **Background:** 6-scope dynamic research through Deep Agents.
- **Real phenomenon:** DYN-05 failed after one model call with
  `OpenAIConnectionError` and was recorded `unverified_research`.
- **Root cause:** `*ConnectionError` was not in the retryable set, so one
  transient transport error failed the task. The data was not sparse.
- **Fix:** classify transient `*ConnectionError` / `*TimeoutError` as retryable
  through the existing bounded governor loop. Clean rerun: 6/6, 0 transport
  failures.
- **Remaining limit:** bounded retries are not infinite; a sustained provider
  outage still fails the task and is reported, not hidden. Synthetic scopes,
  single run.

### 3.4 Java publish response loss → idempotent replay

- **Background:** publish is one atomic transaction; the client can lose the
  response after commit.
- **Real phenomenon:** a legitimate retry of the same publish could otherwise
  re-upsert rows / duplicate audit, or be answered as an unrelated conflict.
- **Root cause:** `PUBLISHED` is terminal and there was no read-only replay keyed
  by the committed request id.
- **Fix:** when state is `PUBLISHED` and the retry carries the **same
  `X-Request-Id`** as the committed publish audit, return a **read-only replay**
  of the committed publish log (no upsert, no audit). A different or missing id
  gets **409**. Invalid batches close via `DRAFT`/`VALIDATION_FAILED →
  REJECTED`; `PUBLISHED`/`REJECTED` stay terminal.
- **Remaining limit:** DB idempotency key is unique on the key only (actor scope
  is enforced in the service; a wider constraint is a follow-up); single-node
  semantics, not distributed exactly-once.

### 3.5 Routing boundaries — unknown entity, multi-turn replay, candidate enumeration

- **Background:** the frozen hard set and the 30-case development holdout
  exercise unknown entities, standalone multi-turn cases and open enumeration.
- **Real phenomenon:** (a) unknown synthetic provinces / unknown schools /
  enrollment-plan questions about unknown entities fell into slot-collection
  clarification instead of an explicit insufficiency; (b) standalone multi-turn
  cases had no server context because the API persists by `session_id` and does
  not accept a client-supplied history; (c) “能上哪些大学” enumeration used only
  the `稳` rank band, returning a narrow, incomplete core.
- **Root cause:** the deterministic boundary matched only some fact cues and had
  no unknown-demo-province check; the harness did not replay history into the
  server-owned session; `query_eligible_schools` filtered to the `稳` band.
- **Fix:** explicit scoped refusal for unknown demo provinces, unsupported
  years, multi-year comparison and unknown schools; enrollment-plan fact cues
  added; the harness replays `conversation_history` into the same server-owned
  session (adopting `server_session_id`/token); enumeration now covers every
  reachable school for the exact scope, and partial enumeration is reported as
  **incomplete, not a wrong fact**.
- **Remaining limit:** keyword/heuristic boundaries can still miss; history
  replay is best-effort; these observations are diagnostic and synthetic, not a
  blind holdout.

---

## 4. Boundaries and "do not say"

**Boundaries**

- No **100% model accuracy**: 22/22 is strict task success on a synthetic frozen
  set, single run, `independence=false`.
- No **independent blind human Gold**: gold is AI-assisted/objectively verified,
  owner-attested; the 30-case holdout is Owner-approved (`human.review=true`,
  `reviewer=Xander`, 2026-12-08) but owner-attested, not an independent blind
  review (`independence=false`).
- No **production / UAT / SLA**: production is **HOLD**; no real admissions
  data, no real users, no revenue.
- **N/A is not a rate.** Wrong-accept `N/A (denominator 0)` and fallback-rescue
  `N/A (0 gate rejections)` mean those paths were not exercised.

**Do not say**

- “**32/32**” or “**39/39**” as accuracy. Neither is a model-accuracy claim.
- “90→30 calls / 298.9→93.9 s is an accuracy improvement.” It is the
  cost/latency axis; both arms are 22/22. The pass-rate axis is separate
  (12/22 → 22/22).
- “0/0 wrong-pass” or “0/16 false-kill” as a success rate; report the
  denominator and N/A boundary.
- “ADV-POL-16 rescued a real wrong conclusion.” It was a **correct draft
  false-killed**; the fix was negation recognition.
- “Rescue 1/1” framing for ADV-POL-16.
- “Deep Agents / Harness is proven better.” The structured comparison favors
  the fixed workflow; no accuracy advantage.
- “Hybrid RAG”, or Recall/MRR/NDCG on Gaobao (no retrieval gold here).
- “Memory/Context/Skills improved results.” The real A/B showed no stable gain,
  +37% input tokens; default OFF.
- “已上线 / 生产验证 / 真实招生数据 / 推荐准确率.”
- “seven independent agents / seven workflows.” The seven-path router emits
  labels, not seven separate workflows.
- Any employment, company or production attribution; any real user or revenue
  number.
- Any presentation of fault injection as a production incident, or of the
  30-case holdout as production accuracy.

---

## 5. Source reading route (real files)

1. Health/reliability: `server/routes/health.py` → `db/database.py` →
   `tests/test_startup_and_health.py` → `scripts/verify_java_compose_ci.sh` →
   `benchmarks/load/run_suite.py` → `.github/workflows/java-services.yml`.
2. Chat/evidence: `server/routes/chat.py` → `server/routes/answer_gate.py` →
   `server/graph/nodes/{boundary,intent,source_attribution,judge_node}.py` →
   `benchmarks/b_lite_20261206/eval_chat.py` →
   `benchmarks/b_lite_20261206/metrics_contract.py` →
   `tests/test_hard_case_remediation.py`.
3. Java write domain:
   `java-services/catalog/src/main/java/com/xsuperplay/gaobao/catalog/{AdmissionImportService,AdmissionImportState,AdmissionImportWriteRepository,AdmissionImportController}.java`
   → `AdmissionImportMySqlIT.java`.
4. Research: `server/agent/admissions_research_taskrun.py` →
   `server/agent/admissions_deepagents.py` → `server/agent/llm_reliability.py`.
5. Ledgers and receipts: `docs/evaluation/INDEX.md` →
   `docs/evaluation/final-hard-case-20261207.md` → `docs/bad-cases.md` →
   `artifacts/remediation_20261207/` → `artifacts/g04_3_20261207/` →
   `artifacts/research_eval_20261206/`.
