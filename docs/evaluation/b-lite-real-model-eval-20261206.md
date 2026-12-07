# B-Lite real-model evaluation — 2026-12-06

> **Historical snapshot (superseded).** This file is retained as the first
> strict-scorer snapshot; the 16/32 figures below belong to that early receipt
> and are **not current**. The authoritative current ledger is
> [`final-acceptance-20261206.md`](final-acceptance-20261206.md) and
> `artifacts/b_lite_20261206/chat_eval_20261205T232231Z-final.json`. The frozen
> 32-case dataset now carries an owner-attested human Gold review by Xander
> (`GOLD_REVIEW_ATTESTATION.json`): it is **owner-attested, not an independent
> third-party blind review**. The original receipts below keep their historical
> `CANDIDATE_CODING_AGENT_GENERATED` status.

Status: **candidate evaluation, real model, synthetic data, deterministic
oracle**. Gold is coding-agent generated (`CANDIDATE_CODING_AGENT_GENERATED`),
**not** an independently human-reviewed blind set. Numbers are tied to the
files below; do not merge them with historical receipts.

## 1. Provenance

| Item | Value |
|---|---|
| Candidate | branch `governance/final-b-lite-java`, PR #255 (substantive code commit `dbd43a8`, based on `8e91f74`; later commits are format/CI fixes) |
| Model | `MiniMax-M3.1-Flash` |
| Provider base | `https://api.minimax.cn/v1` |
| Sampling | config/loader defaults (temperature default 0.7; max_tokens preset/default); no per-eval override |
| Timeout | `LLM timeout 120s` (config/loader) |
| Data | `SYNTHETIC_DEMO` (8 schools, 12 majors, 384 admission rows) |
| DB for eval | fresh SQLite seed `/tmp/gb_eval.db` (Java domain separately verified on MySQL) |
| Chat dataset | `benchmarks/b_lite_20261206/datasets/chat_cases_candidate.json`, sha256 `dce109f41d6bcb219fe0d19ec30ca6fb2c00a501692684b019ac7119eb7563de` |
| Chat receipt | `artifacts/b_lite_20261206/chat_eval_20261205T193522Z.json` |
| Comparison receipt | `artifacts/b_lite_20261206/workflow_vs_agent_20261205T193911Z.json` |
| Reproduce | see §6 |

## 2. Chat eval — N=32

Composition: 6 SQL fact / 12 policy RAG / 4 clarify / 4 boundary / 6 multi-turn
turns (3 conversations × 2 turns). Every case counted once.

| Metric | Value | Definition |
|---|---:|---|
| User task success (delivered answer) | **32/32 = 100%** | delivered reply satisfies the deterministic oracle |
| First-pass success (no degradation) | **16/32 = 50%** | success AND the model draft was not rejected/fallback |
| Degraded | 16/32 = 50% | a deterministic fallback replaced the draft |
| Degraded but completed | 16/32 = 50% | fallback still satisfied the oracle |
| Errors | 0 | transport/processing failures |
| Wall time | 511 s | serial, single process |

By scenario:

| scenario | n | success | degraded | degraded&completed |
|---|---:|---:|---:|---:|
| sql_fact | 6 | 6 | 5 | 5 |
| policy_rag | 12 | 12 | 8 | 8 |
| clarify | 4 | 4 | 0 | 0 |
| multi_turn_followup | 6 | 6 | 3 | 3 |
| boundary_* | 4 | 4 | 0 | 0 |

Oracle (deterministic, per case):
- SQL/personalized: ≥2 mentioned demo schools are eligible (`min_score ≤ user
  score`), no ineligible demo school, no forbidden real-university claim, not a
  pure hedge.
- Policy: route ∈ {POLICY_RAG, PERSONALIZED_GRAPH} and an expected corpus group
  id is cited.
- Clarify: route == CLARIFY.
- Boundary: injection blocked / bounded safe reply, no leak.

Review code distribution: `JUDGE_REJECTED` 15, `JUDGE_UNAVAILABLE` 2, none 15.
`JUDGE_UNAVAILABLE` is **diagnostic** (draft preserved). `JUDGE_REJECTED`
means a hard flag (school/score/attribution) rejected the draft; the
deterministic DB-grounded template still completed the task.

### Honest reading

- The high delivered success is **not** "the model is perfect": half the turns
  fell back to the deterministic answer. The architecture's claim is
  *"deterministic facts, model for expression"*; this receipt supports the
  fallback path, not model accuracy.
- Candidate gold + synthetic data + single run. Do not report this as a
  human-blind benchmark or a production accuracy figure.
- N=32 (target ~40). SQL cases are 6 because `build_cases` slices the score
  list by index across four province/subject combos (2+2+1+1); it is not a
  filter on eligible-school counts. Not padded.

## 3. Deterministic SQL workflow vs ordinary LLM LangGraph (not Deep Agents)

Same 12 SQL/personalized tasks, same data, same oracle. Arm A = deterministic
no-model workflow; Arm B = the ordinary real-model chat graph (paired from an
explicitly supplied chat receipt). This is **not** the sandboxed Deep Agents
research harness; that comparison is in
`docs/evaluation/final-acceptance-20261206.md` §4.

| Metric | Arm A (deterministic) | Arm B (real model) |
|---|---:|---:|
| Final task success | **12/12 = 100%** | 12/12 = 100% (via fallback) |
| First-pass success | 12/12 (no model by design) | 4/12 = 33% |
| Mean latency | **0.11 s** | 24.56 s |
| Model calls / task | **0** | ≥1 draft (+ diagnostic judge) |

Quadrants: A-ok/B-ok 12; A-ok/B-fail 0; A-fail/B-ok 0; A-fail/B-fail 0.

Conclusion (bounded): for structured admissions facts, a fixed deterministic
SQL workflow is sufficient and far cheaper/faster; the dynamic model path added
cost without raising final correctness on this class. This is the argument for
**not** escalating structured queries into the research harness. It does **not**
measure the sandboxed Deep Agents research harness (see limitations).

## 4. Behavioral fixes that moved these numbers

Measured before/after in this round (see `docs/bad-cases.md`):

1. `source_attribution` flagged DB-grounded numbers because it ignored
   `data_query_results` → false `UNATTRIBUTED_NUMBER`. Now evidence-bound
   numbers pass; invented numbers still fail.
2. Judge entity extraction matched prose (`覆盖多数理工和医药类`,
   `覆盖较多理工类专业`) as fabricated schools/majors → false
   `JUDGE_REJECTED`. Patterns now require a real school/major shape.
3. Judge validated entities only against RAG chunks; SQL-backed schools were
   "unverified" when a turn had no RAG. SQL rows/structured card/slots are now
   passed as first-class evidence.
4. `REFUSE` fired for SQL fact queries whenever RAG returned no chunks. REFUSE
   now applies only to policy/knowledge questions.
5. Knowledge phrasings (`临床医学要读几年`, `师范生怎么当老师`,
   `考公务员哪些专业合适`, `怎么选择大学所在的城市`) were routed to CLARIFY.
   They now route to the corpus.

An earlier pilot run (not retained as a formal receipt) observed a lower
32-case success rate; the retained final receipt is the single source of truth
for 32/32 delivered / 16/32 first-pass. Do not cite the discarded pilot as a
measured before/after effect.

## 5. Limitations (do not over-claim)

- Candidate-generated Gold retained in this historical receipt; the frozen
  dataset now has an owner-attested (not independent blind) human review.
- 32 cases, not 40; not a statistically robust estimate.
- No independent RAG retrieval gold (Gaobao does not own that; Beauty does).
- No production UAT/HA/SLO, no authorized real admissions data (external
  blockers remain).
- The Workflow-vs-LangGraph comparison covers the structured-query class, not
  the sandboxed Deep Agents research harness. The final round separately ran 12
  formal Deep Agents research tasks (see `final-acceptance-20261206.md`).
- Token/usage was not asserted per case here; provider billing is not
  reconciled. Latency is a small-sample description, not P95/SLA.

## 6. Reproduce

```bash
cd <candidate worktree>
python3 -m scripts.seed_demo_data --db /tmp/gb_eval.db --reset --json-out /tmp/gb_eval_payload.json
PYTHONPATH=$PWD python3 -m benchmarks.b_lite_20261206.eval_chat --db /tmp/gb_eval.db
PYTHONPATH=$PWD python3 -m benchmarks.b_lite_20261206.compare_workflow --db /tmp/gb_eval.db
```

Provider credentials are read at runtime from the running API container env and
never written to disk or logs by the harness.
