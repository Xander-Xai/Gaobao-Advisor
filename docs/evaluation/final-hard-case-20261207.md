# Final hard-case, Evidence Gate and dynamic-research calibration (2026-12-07)

Status: synthetic `SYNTHETIC_DEMO` engineering evidence. Not real admissions
data, not a production accuracy claim, not an independent blind human review.

**Final code SHA:** `d0528b8f6a67794fc4f6381c45951244842b7016`
(`git_dirty=false` for the final runs). Model: `MiniMax-M3.1-Flash`.

The 2026-12-06 write-up remains as the historical round that found the root
causes. This page is the authoritative final calibration for PR #258.

## 1. What changed (root causes, not re-labelled gold)

1. **Enumeration used only the `稳` rank band.** A "能上哪些大学" question
   returned the narrow core (often one school), so the answer was incomplete.
   `query_eligible_schools` now enumerates every school whose lowest observed
   score is reachable for the exact province/subject/year scope.
2. **Unsupported year / unknown entity fell into slot collection.** A 2026
   request or a non-existent school was asked "which province?" instead of an
   explicit insufficiency. A deterministic boundary now returns a scoped
   refusal for unsupported years, multi-year comparison, and unknown schools.
3. **A 2024 request was refused even though 2024 data existed.** The data query
   is now year-aware; the year-scope gate still refuses a year that is not in
   the dataset.
4. **The Evidence Gate could not bind school/score/province/subject/major or
   detect a cited-but-inverted conclusion.** Clause-level association checks and
   an evidence-anchored conclusion-contradiction check were added. A generic
   "最近匹配分数线是 520 分" is not treated as a school-bound claim, so correct
   prose is not false-killed.
5. **A transient provider transport error was not retried.** The observed
   failure was `OpenAIConnectionError` (not in the retryable set); the research
   task was then reported as `unverified_research`. Transient
   `*ConnectionError`/`*TimeoutError` classes are now retried through the
   existing bounded governor loop.

## 2. Frozen 22-case set: default product config

`benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json`
(sha256 `5ac374f5…29946f`), 6 structured-fact traps, 4 policy-conclusion traps,
4 multi-turn, 2 positive controls, 6 adversarial.

| Metric | Default product config |
|---|---:|
| Strict task success | **22/22 (100%)** |
| Deterministic path | 12 |
| Entered LLM path | 6 |
| Model first-pass (LLM path) | **6/6 (100%)** |
| Degraded | 0 |
| Model calls | 30 |
| Wall | 93.9 s |
| Errors | 0 |

Receipt: `artifacts/remediation_20261207/chat_eval_hard-default-clean2-20261207.json`.

## 3. Model-path ablation (`GAOBAO_DETERMINISTIC_FIRST=0`)

| Metric | Final clean run |
|---|---:|
| Strict task success | **22/22 (100%)** |
| Model first-pass (LLM path) | **16/18 (88.9%)** |
| Degraded | 2 (completed) |
| Model calls | 90 |
| Wall | 298.9 s |
| Errors | 0 |

Receipt: `artifacts/remediation_20261207/chat_eval_hard-model-clean-20261207.json`.

Earlier repeats on the same frozen set and model produced 21/22 with 13/18 and
15/18 first-pass. This is reported as **run-to-run model variability**, not
hidden; the pre-final repeat receipts are not retained in the public repo to
stay within its tracked-size budget. The deterministic product path is stable;
the model path is not guaranteed to be 100%.

## 4. Evidence Gate A/B/C on the same real candidates

B and C reuse the same candidate, so they add no model calls.
A = raw model candidate; B = delivered only if the gate passes; C = gate +
deterministic fallback (the product's actual finalisation).

### Final clean run

| Metric | A raw | B gated | C gate+fallback |
|---|---:|---:|---:|
| Fact-correct / n | 18/18 | 18/18 | 18/18 |
| Wrong-fact leak | 0/18 | 0/18 | 0/18 |
| Gate pass / reject | — | 18 / 0 | — |

Receipt: `artifacts/remediation_20261207/evidence_gate_abc_20261206T185029Z.json`.
No wrong candidate occurred in this run, so wrong-pass/false-kill are not
exercised (0/0), not claimed as a success rate.

### Adversarial run — corrected (G04.4 errata)

> **Errata (G04.4, 2026-12-08).** The former claim that this run "produced a
> citation-correct but inverted conclusion (`ADV-POL-16`, '顺序不重要')" is
> **falsified by replay** (`artifacts/g04_3_20261207/adv_pol_16_replay.json`).
> The captured draft actually said "因此，'平行'**不意味着**填报顺序不重要，
> 真正想去的志愿应放在前面" — **semantically correct**. The Gate and scorer
> negation lexicons lacked `不意味着`, so a correct draft was false-killed and
> scored as `A_wrong=true`. The correct reading of this dirty-tree run is:
> **0 wrong conclusions; 1 correct-answer false-kill (`ADV-POL-16`) of 17;
> wrong-pass N/A (no wrong candidates); "rescue 1/1" = a falsely-killed correct
> answer was recovered by deterministic fallback.** The original numbers are kept
> below as history only; the underlying receipts are not deleted or rewritten.

Pre-final real-model run (base `9941b73`, tree `8c406c6`, `git_dirty=true`):

| Metric | Original (historical) | Corrected (G04.4) |
|---|---:|---:|
| A raw fact-correct | 16/18 | 17/18 (ADV-POL-16 correct; HARD-POL-07 lexically incomplete) |
| A wrong-conclusion leak | 1/18 | **0** |
| Correct answers falsely killed | 0/16 | **1/17 (`ADV-POL-16`)** |
| Wrong answers passed by gate | 0/1 | **N/A (no wrong candidates)** |
| Gate rejection recovered by fallback | 1/1 | 1 falsely-killed correct answer recovered |

Receipt: `artifacts/remediation_20261207/evidence_gate_abc_20261206T172006Z.json`
(`git_dirty=true`), replayed in `artifacts/g04_3_20261207/adv_pol_16_replay.json`.
The historical receipt's own source eval
(`chat_eval_hard-model3-20261207.json`) already recorded
`ADV-POL-16 dimensions.no_wrong_conclusion = True`, confirming the "leak" was a
re-scoring artifact, not a model error. **Version attribution:** this historical
dirty-tree experiment belongs to base `9941b73` (tree `8c406c6`), not to the
clean calibration `d0528b8`; the authoritative clean Evidence Gate result is
`evidence_gate_abc_20261206T185029Z.json` on `d0528b8`. The final clean run has
no wrong candidate, so wrong-pass/false-kill are not exercised (0/0), not a rate.

### Offline gate probes

`artifacts/g04_3_20261207/evidence_gate_probes.json`: **32 probes**, 0
false-kill / 0 false-accept (the earlier 29-probe
`artifacts/remediation_20261207/evidence_gate_probes.json` is historical).

| Gate | Probes | False-kill | False-accept |
|---|---:|---:|---:|
| numeric containment | 5 | 0 | 0 |
| policy 4-gram grounding | 3 | 0 | 0 |
| hard hallucination flags | 7 | 0 | 0 |
| structured association (school/score/province/subject/major) | 6 | 0 | 0 |
| policy conclusion contradiction | 11 | 0 | 0 |
| **Total** | **32** | **0/17** | **0/15** |

The probes include the `不意味着` / `不能说明` negated-correct regressions that
the historical scorer false-killed, plus trailing refutations, cross-school
comparisons, and a normalized major claim.

## 5. Dynamic research (6 scopes) and DYN-05

`benchmarks/research_dynamic_scopes_20261206.json`: 3 complete (DYN-01/02/03),
2 `partial_missing_year` (DYN-04/05), 1 `no_data` (DYN-06).

**DYN-05 root cause:** the 2026-12-06 run failed after one model call with an
`OpenAIConnectionError`; the transport error was not classified as retryable and
the task was recorded as `unverified_research`. It was **not** a sparse-data
failure. The retry classification is fixed; the clean rerun verifies recovery.

Final clean run (`git_dirty=false`, SHA `d0528b8`):

| Metric | Value |
|---|---:|
| Contract satisfied | **6/6** |
| Complete / partial / expected refusal / failed | 3 / 2 / 1 / 0 |
| Transport failures | 0 |
| Sandbox executions | 5 |
| Model calls (attributed / unattributed) | 36 / 36, 0 |
| Input / output tokens | 164,052 / 7,097 |
| Wall | 141.8 s |

Per task: DYN-01/02/03 `VERIFIED_RESEARCH`; DYN-04/05
`VERIFIED_PARTIAL_RESEARCH` (`NEEDS_REVIEW`, 6 groups each); DYN-06 expected
`no_admission_history`. Receipt:
`artifacts/remediation_20261207/research_eval_20261206T185307Z.json`.

### Fixed workflow vs dynamic Agent

| Metric | Fixed workflow (A) | Deep Agents (B) |
|---|---:|---:|
| Contract (paired run) | 6/6 | 5/6 (DYN-05 transport) |
| Model calls (paired run) | 0 | 30 |
| Tokens (paired run) | 0 | 135,549 |
| Wall, per-task mean (paired run) | 0.0159 s/task | 29.36 s/task |
| Sandbox executions (paired run) | 0 | 4 |

Clean 2026-12-07 rerun (dynamic only, whole group of 6 scopes): contract 6/6,
36 attributed calls, 164,052 / 7,097 tokens, **141.8 s total (≈23.6 s/task
mean)**, 5 sandbox executions.

**Metric-unit boundary:** the fixed-workflow `0.0159 s` and the dynamic
`29.36 s` are **per-task means from the same paired 2026-12-06 receipt**
(`artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T150433Z.json`);
the `141.8 s` is the **whole-group total of the separate clean rerun**, not a
per-task figure. Do not subtract `0.0159 s` from `141.8 s`, and do not present
them as one "vs" comparison. A is the deterministic arm from that paired
receipt; the fixed-workflow code path is unchanged. **No accuracy or contract
advantage for the dynamic Agent on this approved structured scope, at materially
higher cost and latency.** Its demonstrated value is sandbox execution and
coverage/failure contract handling, not correctness superiority. The earlier
2026-12-06 observation of 5/6 and the later 6/6 are both retained: the failure
was a transport-retry gap, not evidence that sparse data defeats the Agent.

## 5a. Evaluation candidate metrics (whole-group, same frozen 22-case set)

These are the primary evaluation candidate metrics. All are on the **same frozen
22-case hard set** and are **whole-group** figures, not single-task latencies.

| Metric | Before | After | Change |
|---|---:|---:|---:|
| Hard-set strict pass rate | 12/22 = **54.5%** (`hardgate-final-0f335f8`) | 22/22 = **100%** (default product config) | +45.5 pp |
| Model calls | 90 (model-path ablation) | 30 (default product config) | **-66.7%** |
| Whole-group eval wall | 298.9 s (model-path ablation) | 93.9 s (default product config) | **-68.6%** |

Reading rule: the pass-rate row is before→after on the frozen set; the call and
wall rows compare the model-path ablation (90 calls / 298.9 s) with the default
product config (30 calls / 93.9 s) on the same set, both at 22/22. These are
**not** the per-task means in §5. The `12/22` source run
(`hardgate-final-0f335f8`) had its own totals of **82 calls / 357.1 s**; do not
attach the `90` / `298.9 s` figures to the `12/22` run. Denominators: `22/22`
is the full 22-case set; `18/18` is the 18 captured model-draft subset
(n=18/22); `16/18` first-pass is over the 18 model-path tasks and `6/6`
first-pass over the 6 LLM-path tasks (n=6/22). Limits to keep attached: synthetic
`SYNTHETIC_DEMO` data; frozen regression/hard set (not an independent holdout or
blind human review, `independence=false`); single-run observation with observed
model run-to-run variability (earlier repeats 21/22); not production admissions
accuracy.

### Errata (2026-12-09, documentation-only)

- **DYN-06 business outcome vs task status.** The `3 / 2 / 1 / 0` row in §5 is a
  **business-outcome** classification. DYN-06's terminal task status is
  `FAILED` with `failure=no_admission_history`; the evaluator reclassifies it as
  an expected refusal and reports `0 failed`. Always disclose the underlying
  FAILED status when quoting "0 failed"; the historical run and receipt are
  otherwise unchanged.
- The formal 12-scope research receipt has the same pattern for RES-012
  (`FAILED` / `no_admission_history`; 0 transport; 11 sandbox).

## 6. Reproduce

```bash
# default product config
PYTHONPATH=$PWD python3 -m benchmarks.b_lite_20261206.eval_chat \
  --db /tmp/gb_eval.db --payload /tmp/gb_eval_payload.json \
  --dataset benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json \
  --out artifacts/remediation_20261207

# model-path ablation + gate capture
GAOBAO_DETERMINISTIC_FIRST=0 PYTHONPATH=$PWD python3 -m benchmarks.b_lite_20261206.eval_chat \
  --db /tmp/gb_eval.db --payload /tmp/gb_eval_payload.json \
  --dataset benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json \
  --out artifacts/remediation_20261207 --capture-gate-dir /abs/private/dir

# A/B/C (no model calls)
PYTHONPATH=$PWD python3 -m benchmarks.b_lite_20261206.evidence_gate_experiment \
  --eval artifacts/remediation_20261207/chat_eval_<id>.json \
  --capture-dir /abs/private/dir \
  --dataset benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json \
  --payload /tmp/gb_eval_payload.json --out artifacts/remediation_20261207

# offline gate probes
python3 -m benchmarks.evidence_gate_probes --out artifacts/remediation_20261207/evidence_gate_probes.json

# 6-scope dynamic research
PYTHONPATH=$PWD ADMISSIONS_RESEARCH_IMAGE_ID=sha256:<digest> \
  /tmp/gb-research-venv/bin/python benchmarks/research_eval_synthetic_12.py \
  --source-db <synthetic.sqlite> --work-dir /tmp/gb_research_clean \
  --scopes benchmarks/research_dynamic_scopes_20261206.json \
  --out artifacts/remediation_20261207
```

## 7. Boundaries

- All data is synthetic and marked `SYNTHETIC_DEMO` / `EVAL_SYNTHETIC_ONLY`.
- Gold is AI-assisted and objectively recomputed, owner-authorized,
  `independence=false`; not an independent blind human review.
- The container chat credential returned HTTP 402 `insufficient_balance`;
  the final Chat runs therefore used the separately configured
  MiniMax-M3.1-Flash key (same model/endpoint family). This is an execution
  credential limit, not a model or product result.
- Provider usage is read from request logs / run aggregates, not a provider
  invoice. Production admissions quality, quota and data authorization remain
  out of scope. Production is **HOLD**.
