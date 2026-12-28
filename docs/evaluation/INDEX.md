# Evaluation index (single source of truth)

This file decides which receipt is **current** and which is a **historical
snapshot**. Dated receipts are immutable: never edit a raw receipt to change a
number — recompute from it, or supersede it.

## How metrics are produced

- Raw receipts live under `artifacts/`; they are written by the harness and
  never hand-edited.
- Chat metrics are **recomputed from the raw receipt** by
  `benchmarks/b_lite_20261206/metrics_contract.py` (mutually exclusive outcomes
  + explicit numerator/denominator/condition). The authoritative recomputation
  is `artifacts/b_lite_20261206/metrics_recomputed_232231Z.json`.
- Research model-call counts are taken at a single boundary: one `end`/`error`
  row per logical model call in a **fresh per-run** request log
  (`artifacts/remediation_20261206/research_call_count_*.json`).
- **Research business outcome vs task status:** a task whose terminal status is
  `FAILED` with `failure=no_admission_history` is reclassified as an expected
  refusal for business-outcome totals. The underlying `FAILED` task status is
  still disclosed; never quote "0 failed" without that qualification.
- **Latency units:** the fixed-workflow `0.0159 s` is a **per-task mean** from
  the paired receipt; the dynamic `141.8 s` is the **whole-group total** of the
  separate clean 6-scope rerun. They are different units and must not be
  subtracted or presented as one comparison.
- **Evaluation candidate metrics — three separate comparisons on the same frozen
  22-case set (do not merge into one before→after):**
  - strict pass: `12/22 = 54.5%` (`hardgate-final-0f335f8`, 82 calls / 357.1 s)
    → `22/22 = 100%` (default product config, 30 calls / 93.9 s);
  - model calls: `90 → 30 (-66.7%)` — model-path ablation (22/22, 298.9 s) →
    default product config (22/22, 93.9 s);
  - whole-group eval wall: `298.9 s → 93.9 s (-68.6%)` — same model-path
    ablation → default product config.
  Synthetic, frozen regression set (`independence=false`), single run; not
  production accuracy.

## Current (2026-12-07 final calibration)

Final hard/dynamic runs are on clean SHA `d0528b8` (`git_dirty=false`). The
2026-12-06 hard/dynamic rows are retained in the historical table below.

The 2026-12-09 Java exact-SHA run is on remediation commit `a79095e` (tree
`baf7d3e`); receipt
[`java-exact-sha-20261209.md`](java-exact-sha-20261209.md). The T-01..T-11
readiness matrix and the Python/frontend test boundaries are in
[`demo-readiness-20261209.md`](demo-readiness-20261209.md).
The older `a3e261c` Java rows (80 unit / 18 IT) are historical.

| Area | Receipt | Status | Notes |
|---|---|---|---|
| Chat strict (final) | `artifacts/b_lite_20261206/chat_eval_20261205T232231Z-final.json` | CURRENT | N=32, MiniMax-M3.1-Flash, owner-attested gold. Recomputed metrics below. |
| Chat recomputed | `artifacts/b_lite_20261206/metrics_recomputed_232231Z.json` | CURRENT | system delivery 32/32 = 9 deterministic SQL + 11 non-degraded LLM-path delivered + 1 deterministic fallback + 7 clarify + 4 refusal; 0 partial. **11/12 is non-degraded LLM-path delivery, not strict first-pass**; strict first-pass is **0/0/unobservable** because the legacy v2 receipt has no `rewrite_attempts`. Clarify 7/7 and refusal 4/4 use `expected_behavior` denominators. |
| Workflow vs model (structured) | `artifacts/b_lite_20261206/workflow_vs_agent_v2_20261205T230413Z.json` | CURRENT | 12/12 pairs; A 12/12 @~0.08s/0 calls; B final 12/12 (7/12 first-pass) @~12.85s/25 calls. |
| Research (formal, 12) | `artifacts/research_eval_20261206/research_eval_20261206T010547Z_reclassified.json` | CURRENT (results; business-outcome reclassification) | 10 complete / 1 partial / 1 **task status FAILED (`failure=no_admission_history`)**; the evaluator reclassifies it as an expected business refusal and reports `failed=0` — the underlying FAILED status is retained here. 0 transport; 11 sandbox. **Call count retired** (see note). |
| Research paired | `artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T010559Z.json` | CURRENT (with `git_dirty=true`) | contract 12/12 both; fact hash 11/11. |
| Research call-count smoke | `artifacts/remediation_20261206/research_call_count_smoke_rs4.json` | CURRENT | 1 task, 7 calls, 7 attributed, 0 unattributed. |
| Research transient-fail | `artifacts/remediation_20261206/research_call_count_transient_fail_rs3.json` | CURRENT | 1 task, 8 calls incl. 1 `error` row (not hidden). |
| Evidence-gate probes | `artifacts/g04_3_20261207/evidence_gate_probes.json` | CURRENT (G04.3) | **32 offline probes** (5 numeric, 3 4-gram, 7 hard-flag, 6 structured-association, 11 policy-conclusion); 0 false-kill / 0 false-accept. Adds `不意味着` / `不能说明` negation regressions. The 29-probe `artifacts/remediation_20261207/evidence_gate_probes.json` is historical. |
| Hard chat set, default product config | `artifacts/remediation_20261207/chat_eval_hard-default-clean2-20261207.json` | CURRENT | N=22 dataset sha256 `5ac374f5…` (clean commit `d0528b8`); **22/22**, 12 det, 6 LLM, 6/6 first-pass on the 6 LLM-path tasks (n=6/22), 0 degraded, 30 calls, 93.9s, 0 errors. |
| Hard chat set, model path | `artifacts/remediation_20261207/chat_eval_hard-model-clean-20261207.json` | CURRENT | `DETERMINISTIC_FIRST=0`: **22/22**, 16/18 first-pass, 2 degraded, 90 calls, 298.9s, 0 errors, clean SHA. Earlier repeats 21/22 (13/18, 15/18) observed; pre-final repeat raw files not retained for the tracked-size budget. |
| Evidence Gate A/B/C, clean | `artifacts/remediation_20261207/evidence_gate_abc_20261206T185029Z.json` | CURRENT | same real candidates: 18/18 correct in A/B/C (model-draft/capture subset, n=18/22), 0 leak, 0 false-kill, 0 gate reject. **No wrong candidate occurred, so wrong-pass is N/A (0/0), not exercised — not a 100% block rate.** |
| Evidence Gate G04.3 targeted A/B/C (16 candidates) | `artifacts/g04_3_20261207/evidence_gate_abc_20261207T163252Z.json` | CURRENT (G04.3, dirty) | 16 targeted historical candidates, one real-model run: **all 16 fact-correct**; correct-answer false-kill **0/16**; wrong-accept **N/A (denominator 0 wrong candidates)**; fallback-rescue **N/A (0 gate rejections)**. This run did **not** exercise error-blocking. `ADV-POL-16` was a **correct-draft false-kill**, fixed — replay `artifacts/g04_3_20261207/adv_pol_16_replay.json`; see G04.4 errata below. |
| Evidence Gate offline probes (32) | `artifacts/g04_3_20261207/evidence_gate_probes.json` | CURRENT (G04.3) | 32 deterministic probes: 17 should-accept → false-kill **0/17**; 15 should-reject → false-accept **0/15**. Separate from the 16-candidate experiment; not a model-accuracy measure. |
| Synthetic development holdout (30) — **not independent** | `artifacts/g04_3_20261207/chat_eval_t03-holdout-initial-20261208.json` | DIAGNOSTIC (G04.3, dirty; Owner-approved 2026-12-08, owner-attested) | N=30 dataset sha256 `c047bbda…`, 6/6/5/5/4/4; first run **system success 23/30** (5 partial, 2 unsafe); **model-path delivery 9/17**; **formal aggregate strict first-pass 9/17 = 52.94%**; **9/9 is a successful-and-observable subset** (9 strict successes among the 9 cases with observable `rewrite_attempts`), not the aggregate rate; clarify 3/3; refusal 6/8; 5 fallback; 73 calls, 623.4s. `git_sha=a3e261c`, `git_dirty=true` — a dirty diagnostic on the pre-fix tree, **not** clean `0450a56` and **not** production accuracy. `deterministic_path=0` is a label-count artifact (4 deterministic completions were `DETERMINISTIC_ONLY`, not `DETERMINISTIC_PATH`); `deterministic_completion_path` now exposes both. Independent regression subset 6/8 (distinct run) in `chat_eval_t03-holdout-regression-20261208.json`; `HOLD-MT-17` there was a 401 harness-replay artifact, not model output. |
| F-027A policy-synonym rejudge | `artifacts/g04_4_20261208/policy_synonym_rejudge_g04_4.json` | DIAGNOSTIC (G04.4; Owner-approved 2026-12-08) | Offline re-score of the **original stored** HOLD-POL-07 answers with an evidence-anchored `must_include_synonyms` + `must_include_synonym_groups` overlay (`b-lite-chat-oracle-v2 + policy-synonyms@g04.5`). Baseline still `required_conclusion=false`; variant accepts the canonical term and full equivalents while a bare trigger (e.g. `一旦投档` without `不再检索`) and a wrong-conclusion negative still fail. Owner Xander approved the scheme on 2026-12-08 and synced HARD-POL-07. The historical 23/30 is **not** overwritten. |
| Dynamic research (6), G04.3 recheck | `artifacts/g04_3_20261207/research_eval_20261207T171908Z.json` | DIAGNOSTIC (G04.3, dirty) | 6/6 business outcome: 3 complete / 2 partial / 1 expected refusal (DYN-06 terminal task status **FAILED** with `failure=no_admission_history`); 34 calls, 34 attributed, 0 unattributed; 5 sandbox; 152,722/6,556 tokens; 160.1s. Same research code; dirty flag comes from unrelated G04.3 eval fixes. |
| Evidence Gate A/B/C, adversarial catch (corrected) | `artifacts/remediation_20261207/evidence_gate_abc_20261206T172006Z.json` | HISTORICAL PRE-FINAL (dirty tree on base `9941b73`, tree `8c406c6`, `git_dirty=true`; not part of clean `d0528b8`) | **Corrected in G04.4:** the former "1 wrong-conclusion leak (`ADV-POL-16`)" is a **false-kill of a semantically correct draft**. `ADV-POL-16` draft said "平行不意味着填报顺序不重要" (correct); the Gate/scorer negation lexicon lacked `不意味着`. Corrected counts: wrong conclusions **0**; correct-answer false-kill **1/17** (`ADV-POL-16`); wrong-pass **N/A (no wrong candidates)**; "rescue 1/1" should read "a falsely-killed correct answer was recovered by fallback". Original values retained only as history. |
| Dynamic research (6) | `artifacts/remediation_20261207/research_eval_20261206T185307Z.json` | CURRENT | **6/6 business outcome**: 3 complete / 2 `partial_missing_year` / 1 expected refusal (DYN-06 terminal task status **FAILED** with `failure=no_admission_history`; the evaluator reclassifies it as expected refusal, so `failed=0` is the business-outcome count, not the task-status count); 0 transport; 36 calls, 36 attributed, 0 unattributed; 5 sandbox; 164,052/7,097 tokens; 141.8s; clean SHA. DYN-05 succeeded after the transport-retry fix. |
| Dynamic paired | `artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T150433Z.json` (paired) + clean dynamic above (rerun) | CURRENT | Paired 2026-12-06 per-task mean: A 0 calls / 0.0159 s/task, B 30 calls / 29.36 s/task. Clean 2026-12-07 rerun is a 6-scope whole-group 141.8 s / 36 calls (≈23.6 s/task). Different units; do not subtract. **No accuracy/contract advantage; cost/latency materially higher.** |
| Java unit | `mvn -o -B -ntp -pl catalog,gateway -am test` (catalog 85 + gateway 8) | CURRENT (`a79095e`, tree `baf7d3e`) | Catalog 85 + Gateway 8, 0 failures/errors/skips; no DB. Receipt `docs/evaluation/java-exact-sha-20261209.md`. `a3e261c` was 80 (72 + 8); `v3.3.0` (`7f0c0a2`) was 77 (69 + 8) — historical. |
| Java MySQL IT | `AdmissionImportMySqlIT` | CURRENT (`a79095e`) | 24 IT, 0 failed/skipped; MySQL 8.4.13 at `127.0.0.1:13306`, db `gaobao`, Alembic head `20261206_0013`; CI job `java-mysql-integration`. `a3e261c` was 18; `v3.3.0` was 16 — historical. |

## G04.4 errata and metric unification (2026-12-08)

- **ADV-POL-16 corrected.** The historical "wrong-conclusion leak (`ADV-POL-16`),
  caught/rescued by the gate" is **falsified by replay**. The captured draft was
  semantically correct ("平行不意味着填报顺序不重要，真正想去的志愿应放在前面").
  The Gate and scorer negation lexicons lacked `不意味着`, causing a false-kill and
  a scoring misjudgment. Both were fixed (`server/routes/answer_gate.py`,
  `benchmarks/b_lite_20261206/eval_chat.py`) with positive/negative regression.
  The true narrative is: **correct draft false-killed → negation-word recognition
  fix → positive/negative regression**. Original receipts are retained as history,
  not deleted or rewritten.
- **Two Evidence Gate experiments, reported separately.** (1) G04.3 16 real-model
  candidates: 16/16 fact-correct; false-kill 0/16; wrong-accept N/A (0 wrong
  candidates); fallback-rescue N/A (0 rejects) — **error-blocking was not
  exercised**. (2) 32 deterministic probes: 0/17 false-kill, 0/15 false-accept.
  Do not claim the 16 candidates validated error interception.
- **30-case holdout is a dirty diagnostic, not accuracy.** system 23/30 (5
  partial, 2 unsafe), model-path delivery 9/17, formal aggregate strict
  first-pass 9/17 = 52.94%, with 9/9 only the successful-and-observable subset
  (9 strict successes among the 9 cases with observable `rewrite_attempts`);
  clarify 3/3, refusal 6/8, 5 fallback; regression 6/8 (distinct run),
  `git_dirty=true` on `a3e261c`. `deterministic_path=0` was a label-count
  artifact; `deterministic_completion_path` disambiguates it.
- **Multi-turn harness replay** silently swallowed failures before G04.4; the
  evaluator now records replay diagnostics and classifies a post-replay 401 /
  empty target as `harness_replay_error` instead of a model content failure.

## Historical (do not cite as current)

| Receipt | Why historical |
|---|---|
| `a3e261c` Java baseline | 80 JVM unit (72 catalog + 8 gateway) and 18 real-MySQL IT; superseded by the 2026-12-09 exact-SHA run at `a79095e` (Catalog 85 + Gateway 8 unit, 24 IT). `v3.3.0` was 77/16. |
| `artifacts/b_lite_20261206/chat_eval_hardgate-final-0f335f8.json` | 2026-12-06 hard run: 12/22, 10/18; superseded by the 2026-12-07 clean runs. |
| `artifacts/b_lite_20261206/evidence_gate_abc_20261206T145946Z.json` | 2026-12-06 A/B/C: 16/17 → B/C 0/17; superseded by the 2026-12-07 runs. |
| `artifacts/research_eval_20261206/research_eval_20261206T150333Z.json` | 2026-12-06 dynamic: DYN-05 failed `unverified_research` due to an unretried transport error; fixed and rerun 6/6 on 2026-12-07. |
| `artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T150433Z.json` | 2026-12-06 paired: B 5/6; the failure cause was transport retry, not sparse data. |
| `artifacts/remediation_20261206/evidence_gate_probes.json` | 2026-12-06 offline probes: 15 across 3 gates; superseded by 29 probes across 5 gates. |
| `chat_eval_20261205T193522Z.json` | Early run (16/32 first-pass, 16 degraded). Superseded by `232231Z-final`. |
| `chat_eval_20261205T223550Z-f36da3.json` | Intermediate ablation. |
| `chat_eval_20261205T225557Z-strict.json` | LLM-first ablation (25/32 model-draft, 7 degraded). Kept for the deterministic-first comparison only. |
| `chat_eval_20261205T231706Z-detfirst.json` | Intermediate deterministic-first run. |
| `workflow_vs_agent_20261205T193911Z.json` | Early paired run; superseded by `workflow_vs_agent_v2_20261205T230413Z.json`. |
| `research_eval_20261205T235022Z.json` / `235636Z` / `010527Z` | Reused-log runs; `model_calls` over-counted by cross-run accumulation (90→172→249). |
| `research_eval_20261205T235915Z_reclassified.json` | Early journal-window reclassification (82). |
| `docs/evaluation/b-lite-real-model-eval-20261206.md` | Round write-up citing the early receipt; historical. |

## Research model-call note (why "77" is retired)

The historical "77 calls" (and 90/172/82/249) came from a request log reused
across runs — 90+82+77 = 249 cumulative lines — plus post-hoc journal-window
attribution. It is not reproducible from the retained artifacts, so it is
**retired as a measurement claim**. The harness now counts at one
boundary in a fresh per-run log and reports attributed vs unattributed calls
explicitly; each row is attributed to exactly one task (overlapping windows are
surfaced, not double-counted). A live 1-task run produced 7 calls, 7 attributed,
0 unattributed; the 6-scope dynamic run `research_eval_20261206T150333Z.json`
produced 30/30 attributed, 0 unattributed, 0 overlap ambiguity, and the clean
2026-12-07 rerun `research_eval_20261206T185307Z.json` produced 36/36 attributed,
0 unattributed.

## Related validation snapshots (negative/inconclusive results preserved)

- Context / Skills A/B acceptance (`Context -7.87%` NOT_ESTABLISHED, `Skills 4.8×`
  token cost, `79.2%`): [`docs/validation/minimax-final-acceptance-20261203.md`](../validation/minimax-final-acceptance-20261203.md).
- Semantic long-term memory A/B (default **OFF**, no stable gain, ~`+37%` input
  tokens; external gate [#219](https://github.com/Xander-Xai/Gaobao-Advisor/issues/219)).

## Gold status

Gold is `HUMAN_REVIEWED_OWNER_ATTESTED` (`benchmarks/b_lite_20261206/datasets/GOLD_REVIEW_ATTESTATION.json`),
**owner-attested, not an independent blind review**, and `review_completed_at` is
not recorded. This is a development/regression set, not a model-unseen holdout.
The separate 22-case hard set is `AI_ASSISTED_OBJECTIVE_VERIFIED_OWNER_AUTHORIZED`
(`HARD_GOLD_REVIEW_ATTESTATION_20261206.json`), `independence=false`.

The 30-case `chat_holdout_20261208.json` is covered by its own attestation,
`CHAT_HOLDOUT_20261208_REVIEW_ATTESTATION.json`: after the G04.5 owner review it
records `review_status=HUMAN_REVIEWED_OWNER_ATTESTED_APPROVED`, `reviewer=Xander`,
`human_review=true`, `review_method=OWNER_ATTESTATION`, `review_date=2026-12-08`,
and `independence=false`. The Owner approved the six policy questions, accepted
the 30-case set as a synthetic **development** holdout, approved the HOLD-POL-07
synonym scheme (synced to HARD-POL-07), and accepted the HOLD-MT-17 deterministic
evidence while retaining its historical non-pass. This is an owner-attested
review, **not** an independent third-party blind review, and it does not certify
real-admissions accuracy. The frozen dataset bytes and sha256 are unchanged.
