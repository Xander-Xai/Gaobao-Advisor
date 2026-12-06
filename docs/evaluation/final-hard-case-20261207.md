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

### Adversarial run with a real wrong conclusion

The pre-final real-model run produced a citation-correct but inverted policy
conclusion (`ADV-POL-16`, "顺序不重要"). The gate rejected it:

| Metric | Value |
|---|---:|
| A raw fact-correct | 16/18 |
| A wrong-fact/conclusion leak | **1/18** |
| B gated wrong leak | **0/18** |
| C gate+fallback correct | 17/18 |
| Wrong answers passed by gate | **0/1 (0%)** |
| Correct answers falsely killed | **0/16 (0%)** |
| Gate rejections rescued by fallback | **1/1 (100%)** |

Receipt: `artifacts/remediation_20261207/evidence_gate_abc_20261206T172006Z.json`
(source `chat_eval_hard-model3-20261207.json`, `git_dirty=true`, labelled as the
adversarial pre-final run). The remaining `HARD-POL-07` miss in that run is a
lexical required-term miss ("一旦投档" vs the exact oracle term "一次投档"), not a
wrong fact; the final clean run does not have that miss.

### Offline gate probes

`artifacts/remediation_20261207/evidence_gate_probes.json`: **29 probes**,
0 false-kill / 0 false-accept.

| Gate | Probes | False-kill | False-accept |
|---|---:|---:|---:|
| numeric containment | 5 | 0 | 0 |
| policy 4-gram grounding | 3 | 0 | 0 |
| hard hallucination flags | 7 | 0 | 0 |
| structured association (school/score/province/subject/major) | 6 | 0 | 0 |
| policy conclusion contradiction | 8 | 0 | 0 |

The probes include negated correct conclusions, trailing refutations,
cross-school comparison sentences, and a normalized major claim.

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
| Contract | 6/6 | 6/6 |
| Model calls | 0 | 36 |
| Tokens | 0 | 164,052 / 7,097 |
| Wall | 0.0159 s | 141.8 s |
| Sandbox executions | 0 | 5 |

A is the deterministic arm from the prior paired receipt
(`artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T150433Z.json`);
the fixed-workflow code path is unchanged. **No accuracy or contract advantage
for the dynamic Agent on this approved structured scope, at materially higher
cost and latency.** Its demonstrated value is sandbox execution and
coverage/failure contract handling, not correctness superiority. The earlier
2026-12-06 observation of 5/6 and the later 6/6 are both retained: the failure
was a transport-retry gap, not evidence that sparse data defeats the Agent.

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
