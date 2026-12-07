# INTERVIEW EVIDENCE PACK — Gaobao-Advisor (B-Lite + Java)

Synthetic-data engineering sample. Production **HOLD**. Every number below is
tied to a receipt in the repo. Do not claim real admissions accuracy, real
users, revenue, or production validation.

## 1. 30-second project intro

"Gaobao-Advisor is a full-stack 高考志愿 consultation sample: Vue/Nginx +
Java (Gateway + Spring JDBC catalog) + FastAPI/LangGraph + MySQL/Redis + a
Worker, plus a gated Deep Agents research harness with a Docker sandbox and a
host-side Oracle. My design principle is deterministic facts and model
expression: admissions numbers come from SQL, policy answers from cited RAG,
and when a model draft fails hard evidence gates the deterministic answer still
completes the task. In the last round I added a Java admissions
import→QA→review→atomic-publish closed loop and ran a real MiniMax evaluation
that separates delivered success from first-pass success."

## 2. Resume bullets (choose 3–5; keep the boundary)

1. **Java business closed loop** — Implemented admissions import → validation →
   review → transactional publish in Spring Boot/JDBC on MySQL, with
   idempotency key+canonical hash, actor-scoped idempotency, optimistic
   `(id,state,version)` concurrency, least-privilege reader/writer accounts,
   server-side role auth, audit, and all-or-nothing publish. Verified by 77 JVM unit tests
   (69 catalog + 8 gateway) + 16 HTTP-level real-MySQL integration tests (now in CI) (forced-failure rollback,
   concurrent approve/publish, invisible-until-publish, NULL-major upsert).
2. **Deterministic-first structured queries** — A complete structured query now
   takes the verified SQL/template path without a model call; on 12 structured
   admissions tasks the deterministic arm matched the real-model arm's final
   success (12/12) at 0.08s and 0 calls vs 12.85s and 25 calls. Complex,
   slot-incomplete input still uses the model.
3. **Strict real-model Agent eval** — Rebuilt the chat oracle from
   substring/length checks into independent deterministic dimensions plus
   versioned receipts with MiniMax-M3.1-Flash (N=32): 32/32 task success,
   9 deterministic-path, 11 model first-pass, 1 fallback, 1/32 degraded; 60
   calls / 79,942 tokens. 17 probes prove the oracle rejects the failure modes
   the old scorer accepted.
4. **Evidence-gate correctness, measured on real drafts** — Replaced the loose
   route/boundary checks with explicit allow-lists, clause-level fact association
   (school/score/year/province/subject/major), and an evidence-anchored
   conclusion-contradiction check. Built a frozen 22-case hard set (fact traps,
   conclusion traps, multi-turn, adversarial) and paired A (raw model draft) /
   B (evidence-gated) / C (gate+fallback) on the **same** real candidates. The
   adversarial run caught a real citation-correct but inverted conclusion
   (`ADV-POL-16`): A 16/18 with 1 leak, B/C 0 leak, wrong-pass 0/1, false-kill
   0/16, rescue 1/1. That adversarial run is a **historical dirty-tree
   experiment on base `9941b73` (tree `8c406c6`, `git_dirty=true`)** and is not
   part of the clean `d0528b8` calibration. The final clean run had 18/18
   correct on all three arms, 0 leak, 0 false-kill. 29 offline probes
   (6 association, 8 conclusion) show 0 false-kill / 0 false-accept. Gold is
   AI-assisted/objectively verified, owner-authorized, not blind.
5. **Real Deep Agents research evidence** — Ran 12 formal synthetic research
   tasks through the product endpoints → supervisor → Deep Agents → fixed SQL →
   Docker sandbox → host oracle: 10 complete, 1 partial, 1 expected refusal, 0
   system/transport failures, 11 real sandbox executions, 347k input / 14k output
   tokens. A second 6-scope set (3 complete, 2 `partial_missing_year`, 1
   `no_data`) now satisfies the contract **6/6** for both the fixed workflow and
   Deep Agents. The earlier Deep Agents 5/6 failure was an unretried
   `OpenAIConnectionError`, not sparse data (fixed in this round). Final clean
   Deep Agents: 36 attributed calls, 164,052 input / 7,097 output tokens, 141.8s
   (6-scope whole-group total, ≈23.6s/task mean), 5 sandbox executions, 0
   transport failures. The paired 2026-12-06 receipt gives per-task means:
   fixed workflow 6/6, 0 calls, 0.0159s/task vs dynamic 29.36s/task. The 0.0159s
   and 141.8s are different units and must not be subtracted. The honest claim
   remains **no accuracy/contract advantage on the approved structured scope**,
   at materially higher cost/latency; dynamic value is sandbox execution and
   coverage/failure handling.
   (The historical "77 calls" figure is retired; the count is now taken at a
   single per-run request-log boundary, each row attributed once, validated at
   36/36 attributed with 0 overlaps on the final 6-scope run.)

## 3. Core metrics ledger (from receipts)

| Metric | Value | Boundary |
|---|---|---|
| Java unit tests | 77 pass (69 catalog + 8 gateway) | `mvn test`, JDK 21, no database |
| Java MySQL integration | 16 pass | HTTP-level, MySQL 8.4, idempotency/concurrency/rollback |
| MySQL migration/duplicate | 12 pass | isolated MySQL, head `20261206_0013` |
| Frontend | typecheck + build + 138 tests | Vue 3 + Vitest |
| Chat strict task success | 32/32 | synthetic owner-attested Gold, N=32, single run |
| Chat deterministic path | 9/32 | 0 model calls |
| Chat model first-pass | 11/12 | of the LLM candidate path only; not model accuracy over N=32 |
| Chat fallback / degraded | 1 / 1 of 32 | model error caught by deterministic gate |
| Workflow vs model (structured) | 12/12 @0.08s/0 calls vs 12/12 final (7/12 first-pass) @12.85s | explicit-receipt pairing |
| Research formal tasks | 10 complete / 1 partial / 1 refusal | synthetic EVAL_SYNTHETIC_ONLY |
| Research sandbox executions | 11 | real Docker sandbox, 347k input tokens; historical call count retired |
| Workflow vs Deep Agents (research) | contract 12/12 both; fact match 11/11; A 0 calls vs B many | same snapshot/oracle; per-run call count now unified |
| Hard set, default product config (2026-12-07) | 22/22; 12 deterministic, 6 LLM path, 6/6 first-pass, 0 degraded; 30 calls / 93.9s | frozen 22-case set, AI-assisted objective Gold, `independence=false` |
| Hard set, model path (`DETERMINISTIC_FIRST=0`) | 22/22; 16/18 first-pass; 2 degraded; 90 calls / 298.9s | final clean run; earlier repeats 21/22 (13/18, 15/18) observed; pre-final raw files not retained for the tracked-size budget |
| Evidence Gate A/B/C (real drafts) | adversarial (historical pre-final dirty tree: base `9941b73`/tree `8c406c6`/`git_dirty=true`): A 16/18, 1 leak → B/C 0; wrong-pass 0/1; false-kill 0/16; rescue 1/1; clean `d0528b8`: 18/18 all arms | same candidates shared by A/B/C; `ADV-POL-16` catch; dirty run is not part of clean calibration |
| Dynamic research (6 scopes) | paired per-task mean A 0 calls / 0.0159s vs B 30 calls / 29.36s; clean rerun whole-group B 6/6 / 36 calls / 164,052+7,097 tokens / 141.8s / 5 sandbox | synthetic; no accuracy advantage; 0.0159s (per-task) and 141.8s (whole-group) are different units; earlier B 5/6 was an unretried connection error, now fixed |
| Resume candidate metrics (whole-group, frozen 22-case set) | pass 12/22=54.5%→22/22=100%; calls 90→30 (-66.7%); wall 298.9s→93.9s (-68.6%) | synthetic, frozen regression set, single run; not production accuracy |
| Research call attribution | 36/36 attributed, 0 unattributed, 0 overlap ambiguity | final clean 6-scope run; historical 30/30 retained |

Never present 32/32 as model accuracy, real admissions accuracy, blind
generalization or production validation.

## 4. Three technical highlights

1. **Deterministic facts vs model expression.** SQL/RAG evidence + number/
   entity/source gates; no-evidence policy → refuse; rejected draft → DB-grounded
   template; invented numbers/entities still fail.
2. **Controlled research + trust boundary.** Research is a separate, gated path
   (authorization → journal/lease/CAS → Deep Agents → sandbox → host Oracle);
   the model cannot self-certify completion.
3. **Java write domain with real transactional guarantees.** Staging separated
   from published truth; publish is one transaction with idempotency and
   optimistic concurrency; the read side only ever sees published rows.

## 5. Bad cases to tell (details in `docs/bad-cases.md`)

- Source attribution flagged DB-bound numbers (evidence-blind) → evidence-bound
  exemption; invented numbers still rejected.
- Judge regex extracted prose as schools/majors → suffix-required patterns.
- Judge only saw RAG, not SQL rows → SQL rows are evidence.
- REFUSE killed SQL fact queries on empty RAG → scope REFUSE to policy.
- Narrow knowledge keywords forced CLARIFY → broadened routing.
- Plus prior: worker no-Redis governor fallback, unverified_finish host
  finalization, subject mismatch 10/15→0/15, policy RAG over-kill, worker idle
  false fault.

Separate in speech: real historical defect / historical-fixed / this-round
fixed / limitation. Do not present fault injection as a production incident.

## 6. Likely interview questions

1. *Why not use Deep Agents for every query?* Structured facts need a
   deterministic path; the paired result shows a fixed SQL workflow is faster,
   cheaper and equally correct there. Research is for multi-step, adaptive,
   cross-source tasks.
2. *What does LangGraph actually buy you?* Deterministic state/edges around
   profile check, SQL, RAG, gates and rendering — controllable orchestration,
   not an autonomous agent.
3. *How do you keep admissions facts correct?* SQL as source of truth, number/
   entity/source gates, no-evidence refusal, safe template fallback, host Oracle
   for research.
4. *Why is Java responsible for data governance?* Import/review/publish is a
   transactional, auditable write domain; Python owns AI and evidence. One
   owner per business write, published rows are the only shared truth.
5. *How is publish atomic?* One `@Transactional`: status/version claim → upsert
   → publish log + audit → state; any failure rolls back (proved by forced FK
   failure).
6. *How is idempotency enforced?* Unique `idempotency_key` + `request_hash`;
   replay returns the original, different content → 409; DB constraint is the
   final arbiter.
7. *How do you prevent double publish?* Optimistic conditional update on
   `(id,state,version)`; concurrent publish → one winner.
8. *Does the agent read unreviewed data?* No; reads hit `admission_scores`
   (published); staging tables are never in the read path.
9. *Why is Memory default-off?* Earlier A/B showed no stable gain and +37% input
   tokens; default-off is the honest engineering choice.
10. *How do you avoid eval inflation?* Freeze dataset + oracle, keep full
    denominators, report first-pass vs delivered, keep degraded/failed samples,
    never let the judge override hard rules.
11. *What are the real limits?* Synthetic data only, candidate gold, no human
    blind review, no production UAT/HA/SLO, RAG retrieval gold lives in the
    Beauty project, research harness comparison not run.

## 7. Source reading route

`server/agent/research_routing.py` → `server/routes/chat.py` →
`server/routes/answer_gate.py` → `server/graph/nodes/{source_attribution,
judge_node,intent}.py` → `quality/judge/hallucination.py` →
`server/agent/{llm_reliability,governed_chat_model,
admissions_research_taskrun}.py` → `java-services/catalog/**` →
`migrations/versions/20261206_0012_*.py` / `20261206_0013_*.py` → `benchmarks/b_lite_20261206/`.

## 8. Do NOT say

- "七路径 = 七套工作流" / "seven independent agents".
- "39/39 是准确率" / "32/32 是模型准确率" / "human-blind benchmark".
- "Harness 已被证明更优" (the structured comparison favors deterministic).
- "Hybrid RAG" / Recall/MRR/NDCG on Gaobao (no retrieval gold here).
- "Memory/Context/Skills 提升效果" (negative/not significant historically).
- "已上线/生产验证/真实招生数据/推荐准确率".
- Any employment/company attribution beyond `NEEDS_USER_CONFIRMATION`.

## 9. Career-repo sync suggestion (needs user confirmation)

Proposed files to add to `AI-Career-Interview-OS` (do not overwrite prior
achievements): `projects/gaobao-advisor/b-lite-java-evidence.md` (this pack +
receipt paths), and a claims-ledger entry with the boundaries above. Keep
employment attribution as `NEEDS_USER_CONFIRMATION`. Sync only after the user
confirms.
