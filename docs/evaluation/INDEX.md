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

## Current (v3.3.0 baseline + 2026-12-06 remediation)

| Area | Receipt | Status | Notes |
|---|---|---|---|
| Chat strict (final) | `artifacts/b_lite_20261206/chat_eval_20261205T232231Z-final.json` | CURRENT | N=32, MiniMax-M3.1-Flash, owner-attested gold. Recomputed metrics below. |
| Chat recomputed | `artifacts/b_lite_20261206/metrics_recomputed_232231Z.json` | CURRENT | system success 32/32; model first-pass 11/12 (LLM path); det 9; fallback 1; clarify 7/7; refusal 4/4. |
| Workflow vs model (structured) | `artifacts/b_lite_20261206/workflow_vs_agent_v2_20261205T230413Z.json` | CURRENT | 12/12 pairs; A 12/12 @~0.08s/0 calls; B final 12/12 (7/12 first-pass) @~12.85s/25 calls. |
| Research (formal, 12) | `artifacts/research_eval_20261206/research_eval_20261206T010547Z_reclassified.json` | CURRENT (results) | 10/1/1; 0 transport; 11 sandbox. **Call count retired** (see note). |
| Research paired | `artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T010559Z.json` | CURRENT (with `git_dirty=true`) | contract 12/12 both; fact hash 11/11. |
| Research call-count smoke | `artifacts/remediation_20261206/research_call_count_smoke_rs4.json` | CURRENT | 1 task, 7 calls, 7 attributed, 0 unattributed. |
| Research transient-fail | `artifacts/remediation_20261206/research_call_count_transient_fail_rs3.json` | CURRENT | 1 task, 8 calls incl. 1 `error` row (not hidden). |
| Evidence-gate probes | `artifacts/remediation_20261206/evidence_gate_probes.json` | CURRENT | 15 offline probes; 0 false-kill / 0 false-accept. Offline only — not the business experiment. |
| Hard chat set (22) | `artifacts/b_lite_20261206/chat_eval_hardgate-final-0b5c82b.json` | CURRENT (separate dataset) | N=22 `chat_hard_cases_20261206.json` sha `5ac374f5…`; AI-assisted objective Gold (`independence=false`). success 11/22, first-pass 9/18, 86 calls, 340.1s, 0 errors, `git_dirty=false`. Distinct from the 32-case baseline. |
| Evidence Gate A/B/C | `artifacts/b_lite_20261206/evidence_gate_abc_20261206T135650Z.json` | CURRENT | same real candidates: A 1/18 wrong leak → B/C 0/18; wrong-pass 0/1; false-kill 0/16; rescue 1/1. Repeats: `hardgate4`, `hardgate5`, `hardgate6`. Pre-fix negative: `evidence_gate_abc_…114529Z` (wrong-pass 1.0, retained). |
| Dynamic research (6) | `artifacts/research_eval_20261206/research_eval_20261206T140028Z.json` | CURRENT | 3 complete / 2 partial / 1 refusal; 36 calls, 36 attributed, 0 unattributed; 5 sandbox; `git_dirty=false`. Repeat: `…122931Z` (35/35). Scopes `benchmarks/research_dynamic_scopes_20261206.json`. |
| Dynamic paired | `artifacts/research_eval_20261206/research_workflow_vs_deepagents_20261206T140038Z.json` | CURRENT | contract 6/6 both; fact 5/5; A 0 calls/0.016s vs B 36 calls/171,805 tokens/34.2s. **No accuracy advantage** for dynamic Agent on this scope. |
| Java unit | `mvn test` (catalog 69 + gateway 8) | CURRENT | 77 unit; no DB. |
| Java MySQL IT | `AdmissionImportMySqlIT` | CURRENT | 16 IT; CI job `java-mysql-integration`; MySQL 8.4 @ head `20261206_0013`. |

## Historical (do not cite as current)

| Receipt | Why historical |
|---|---|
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
**retired as a resume/measurement claim**. The harness now counts at one
boundary in a fresh per-run log and reports attributed vs unattributed calls
explicitly; each row is attributed to exactly one task (overlapping windows are
surfaced, not double-counted). A live 1-task run produced 7 calls, 7 attributed,
0 unattributed; the 6-scope dynamic run produced 35/35 attributed, 0 unattributed,
0 overlap ambiguity.

## Gold status

Gold is `HUMAN_REVIEWED_OWNER_ATTESTED` (`benchmarks/b_lite_20261206/datasets/GOLD_REVIEW_ATTESTATION.json`),
**owner-attested, not an independent blind review**, and `review_completed_at` is
not recorded. This is a development/regression set, not a model-unseen holdout.
The separate 22-case hard set is `AI_ASSISTED_OBJECTIVE_VERIFIED_OWNER_AUTHORIZED`
(`HARD_GOLD_REVIEW_ATTESTATION_20261206.json`), `independence=false`.
