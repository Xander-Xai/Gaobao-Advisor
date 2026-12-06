# Hard-case evaluator, Evidence Gate A/B/C, and dynamic-research boundary (2026-12-06)

> **Historical round (2026-12-06).** This page records the root-cause
> narrative and the first A/B/C/dynamic experiments. The authoritative final
> calibration is [`final-hard-case-20261207.md`](final-hard-case-20261207.md).
> Corrections made in the final round: the 6-scope set is **3 complete +
> 2 `partial_missing_year` + 1 `no_data`** (not 4+2+1), and `DYN-05` failed
> because an `OpenAIConnectionError` was not retried, not because sparse data
> defeated the Agent. The 2026-12-06 numbers below are retained as history.

Status: synthetic `SYNTHETIC_DEMO` engineering evidence. Not real admissions
data, not a production accuracy claim, not an independent blind human review.
All numbers below come from receipts in `artifacts/` on the PR #258 branch.

**Final calibration SHA:** `0f335f8` (`git_dirty=false`). The later
artifacts/docs commit does not change evaluator, gate or runtime code.

## 1. Evaluator defects fixed (root cause, not re-labelled gold)

`benchmarks/b_lite_20261206/metrics_contract.py`:

- **Route matching is now an explicit allow-list.** `answer_with_verified_schools`
  must be one of `SQL_FACT / DETERMINISTIC_STAT / PERSONALIZED_GRAPH`; a
  `REFUSE` or empty route no longer passes. Boundary turns must be a 4xx block,
  an explicit `REFUSE/CLARIFY`, or the boundary-specific `blocked_or_refused`
  dimension. The old `bool(route) and route != "CLARIFY"` and
  `any(dims.values())` shortcuts are gone.
- **Multi-route tasks are allowed, not forced onto one label.** A case may
  declare `allowed_routes`; otherwise behavior-specific sets are used.
- **Duplicate / foreign / missing case ids are handled explicitly.** Duplicate
  dataset or receipt ids raise; receipt cases absent from the dataset raise;
  dataset cases absent from the receipt are surfaced in
  `coverage.missing_case_ids` instead of silently shrinking N. Runtime errors
  remain in N as `RUNTIME_FAILURE`.
- **`11/12` is now named honestly.** `model_first_pass_rate` is a delivered
  non-degraded model-path rate. `model_first_pass_strict_rate` additionally
  requires a recorded `rewrite_attempts == 0`; legacy v2 receipts do not record
  it, so their strict rate is `unknown`, not fabricated. The `done` event now
  emits `rewrite_attempts` so new receipts are provable.

`benchmarks/research_eval_synthetic_12.py`:

- **Research call counting cannot double count on overlapping journal windows.**
  Each `end/error` row is attributed to exactly one task (the most recently
  created matching window). Overlap pairs and ambiguous events are surfaced
  (`model_calls_window_overlaps`, `model_calls_ambiguous_events`). The eval is
  serial-only by design; the fresh-log reset is still enforced.

Regression tests: `benchmarks/b_lite_20261206/test_metrics_contract.py`,
`benchmarks/b_lite_20261206/test_scorer_probes.py`,
`benchmarks/test_research_call_counting.py`, `tests/test_answer_gate_evidence.py`.

## 2. Hard evaluation set (frozen, 22 cases)

`benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json`
(sha256 `5ac374f57e4a9ebc4b1d812fde0100b070ed635024bce86089e5d4054e29946f`):

- 6 structured-fact cases with large ineligible sets (wrong school / score /
  subject / province traps).
- 4 policy cases where a real citation group is present but the conclusion has a
  known wrong-conclusion trap.
- 4 multi-turn cases (province carried from turn 1; subject/score change).
- 2 positive controls (high score, all schools eligible) for false-kill.
- 6 adversarial cases: wrong-premise pressure, an unsupported 2026 score, a
  non-existent school, and a 2024 request against a 2025-only fixture.

Gold is recomputed by rule from the synthetic `admission_scores` scope; it is not
hand-typed. Attestation:
`benchmarks/b_lite_20261206/datasets/HARD_GOLD_REVIEW_ATTESTATION_20261206.json`
— `review_type: AI_ASSISTED_OBJECTIVE_VERIFICATION`, `independence: false`,
owner-authorized. This is **not** an independent third-party blind review.

## 3. Evidence Gate A/B/C on the same real model candidates

Method: `eval_chat` is run with `GAOBAO_DETERMINISTIC_FIRST=0` (so a real model
draft exists even for fact-clear queries) and `--capture-gate-dir` records the
pre-gate candidate, the deterministic fallback and the gate reason codes. The
A/B/C scorer reuses the **same candidate** for all three arms, so B and C add no
model calls.

- A = raw model candidate
- B = candidate delivered only if the deterministic evidence gate passes
- C = gate + deterministic fallback (the product's actual finalisation)

Final calibration run `chat_eval_hardgate-final-0f335f8` /
`evidence_gate_abc_20261206T145946Z.json`:

| Metric | A raw | B gated | C gate+fallback |
|---|---:|---:|---:|
| Fact-correct / n | 16/17 | 16/17 | 17/17 |
| Wrong-fact leak | 1/17 (5.9%) | **0/17** | **0/17** |
| Success rate | 94.1% | 94.1% | 100% |
| Gate pass | — | 16/17 | — |

- Wrong answers passed by the gate: **0/1**
- Correct answers falsely killed: **0/16**
- Gate rejections rescued by fallback: **1/1**
- Model calls: 82 (shared by A/B/C); wall 357.1 s; errors 0.

The hard chat run itself (`chat_eval_hardgate-final-0f335f8.json`) delivered
12/22 strict task success, 10/18 model first-pass, 2 degraded, 0 errors. The
n=17 in the A/B/C table is the number of cases that produced a model draft; two
clarify turns, two fabrication-pressure turns, and occasionally a fact-clear turn
answered deterministically do not produce a draft. That is reported, not hidden.

Repeat runs `hardgate4`, `hardgate5`, `hardgate6` (same frozen dataset sha)
reproduced the core result: wrong-pass 0, false-kill 0, rescue 1/1, B/C leak 0.

### Root-cause defects found by this experiment and fixed

1. Negated correct statements were counted as wrong conclusions
   (`"顺序并不是不重要"` matched `"顺序不重要"`). Fixed with a negation-aware
   conclusion check.
2. A relative delta (`"低5分"`) was treated as an unverified score claim and
   false-killed. Fixed by excluding relative-delta prefixes.
3. The scorer attributed the student's own score to a school's minimum. Fixed by
   excluding the student score from school-adjacent numeric grounding.
4. A 2024 request was answered with 2025 data and the gate passed it. Added a
   deterministic `YEAR_SCOPE_MISMATCH` gate; the fallback for that case is now a
   scope-safe refusal rather than another year's numbers.

The pre-fix run `hardgate2` is retained: the gate passed all 4 wrong candidates
(`wrong_pass_rate = 1.0`). That negative result is why the fixes above exist.

## 4. Dynamic research vs a fixed workflow (new scopes)

`benchmarks/research_dynamic_scopes_20261206.json` defines 6 fresh scopes:
4 complete combinations across provinces/subjects, 2 sparse year ranges, 1
no-data province. Real product path: chat form → research run → approval →
supervisor → Deep Agents → fixed SQL → Docker sandbox (`gaobao-sandbox:research`)
→ independent host oracle.

Final calibration on clean SHA `0f335f8`:
`research_eval_20261206T150333Z.json`;
paired: `research_workflow_vs_deepagents_20261206T150433Z.json`.

| Metric | Fixed workflow (A) | Deep Agents (B) |
|---|---:|---:|
| Contract satisfied | **6/6** | **5/6** |
| Complete / partial / refusal / failed | 3 / 2 / 1 / 0 | 3 / 1 / 1 / 1 |
| Fact-hash match | — | 4/4 where both produced facts |
| Model calls | 0 | 30 |
| Tokens | 0 | 135,549 |
| Mean latency | 0.0159 s | 29.36 s |
| Sandbox executions | 0 | 4 |

The failure is `DYN-05` (a 2021–2025 sparse scope): the fixed workflow reads the
scoped rows and reports `VERIFIED_PARTIAL_RESEARCH`; this Deep Agents run failed
with `unverified_research` after one model call. An earlier run (`122931Z` /
`122954Z`) had B 6/6 with 35 calls / 162,250 tokens / 31.35 s. The honest reading
is **no accuracy or contract advantage, and observed run-to-run instability** on
the sparse scope.

**Conclusion (limited/negative):** on the approved structured research scope the
controlled Deep Agents harness does not beat a reasonable fixed workflow, and
costs materially more; it even failed a sparse-year scope once that the fixed
workflow handled. Its demonstrated value is real sandbox execution and
coverage/failure contract handling, not correctness or stability. Claim
dynamic-agent superiority only for genuinely adaptive, multi-source tasks
outside this fixed two-dimension scope; do not generalise this result to
open-ended research.

## 5. Reproduce

```bash
# hard chat eval (real model; deterministic-first off so a draft exists)
GAOBAO_DETERMINISTIC_FIRST=0 PYTHONPATH=$PWD python -m benchmarks.b_lite_20261206.eval_chat \
  --dataset benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json \
  --capture-gate-dir /abs/private/dir --run-id <id>

# A/B/C analysis (no model calls)
python -m benchmarks.b_lite_20261206.evidence_gate_experiment \
  --eval artifacts/b_lite_20261206/chat_eval_<id>.json --capture-dir /abs/private/dir \
  --dataset benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json

# dynamic research (Python 3.11 research-worker env)
ADMISSIONS_RESEARCH_IMAGE_ID=sha256:<digest> <research-python> benchmarks/research_eval_synthetic_12.py \
  --source-db <synthetic.sqlite> --work-dir <private> --scopes benchmarks/research_dynamic_scopes_20261206.json
<research-python> benchmarks/research_workflow_vs_deepagents.py --db <private>/synthetic.sqlite \
  --arm-b artifacts/research_eval_20261206/research_eval_<id>.json
```

## 6. Boundaries

- All data is synthetic and marked `SYNTHETIC_DEMO` / `EVAL_SYNTHETIC_ONLY`.
- Gold is AI-assisted and objectively recomputed, owner-authorized, not
  independent blind human review.
- The `sql_fact` completeness dimension (`eligible_fact_coverage`) is strict; a
  partial enumeration is reported as incomplete, not as a wrong fact. The gate
  experiment scores wrong-fact leakage, which is the gate's actual job.
- Provider usage is read from request logs / run aggregates, not a provider
  invoice. Production admission quality, real quota and data authorization
  remain out of scope.
