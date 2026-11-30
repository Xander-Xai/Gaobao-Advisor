# Policy answer-gate remediation — 2026-12-01

Scope: the 2026-11-29 real-model run reported 30/39 overall and only 1/10
policy-RAG passes, with 33/39 answers degraded. This record covers the delivery
and gate defects found while re-validating that result. It does not claim real
admissions quality, production readiness or independent gold review.

## Root causes (measured, not inferred)

The policy failures were not a single model-quality number. Local probes of the
real consultation entry point (`server/routes/chat.py` → preparation graph →
`generate_chat_candidate`) showed four separate mechanisms:

1. **Judge unavailability discarded valid drafts.** The LLM-as-Judge is
   documented as diagnostic, but an `unscored` judge result (slow provider or
   timeout) replaced the model draft with the deterministic fallback template.
   The template carries sources but no policy text, so the answer failed
   `policy_content_present`. Probe: a clean 987-character policy draft citing
   `G3_career_future` was discarded after the judge timed out.
2. **Generic prose was read as a fabricated entity.** The major-name regex
   captured `创新或管理` and `如部分新兴技术` as `entity_major` flags, which
   then triggered `JUDGE_REJECTED`.
3. **The numeric gate rejected non-admissions numbers.** `UNVERIFIED_NUMERIC_CLAIM`
   rejected whole methodology answers for generic counts/percentages that are
   not admissions facts.
4. **Knowledge-intent coverage gaps.** `选专业时应该关注哪些课程要求？` and
   `回答里为什么要标注来源？` did not match the knowledge list and were answered
   with a profile question.

A fifth issue appeared only after (1) was fixed: with the judge unavailable, a
draft that named a school/major with **no retrieved evidence** could be served.

## Changes

| Area | Change | File |
|---|---|---|
| Judge unavailable | Serve a deterministic-gate-clean draft, drop the placeholder score, flag `JUDGE_UNAVAILABLE` | `server/routes/chat.py` |
| Hard content signals | Fail closed on fabricated/unverified school or major, contradiction, missing attribution, and score/rank/place numbers | `server/routes/chat.py` |
| Numeric containment | Only admissions facts (`分`/`位次`/`名`) are hard-gated; generic counts/percentages stay diagnostic | `server/routes/chat.py` |
| Entity precision | Ignore generic prose fragments captured as fake majors | `quality/judge/hallucination.py` |
| Intent | Recognise selection-method and source questions | `server/graph/nodes/intent.py` |
| Draft budget | `GAOBAO_LLM_TIMEOUT_SECONDS` (default unchanged at 120 s) | `config/loader.py` |

The deterministic evidence gates, source-attribution requirement and the
"knowledge query without RAG evidence is refused" rule are unchanged.

## Verification

- `tests/test_chat_final_answer_integrity.py`, `tests/server/quality/`,
  `tests/test_knowledge_intent_routing.py`, `tests/test_llm_timeout_budget.py`:
  73 passed.
- Consultation/RAG/research SSE flows (`test_rag_demo_e2e`, `test_chat_sse`,
  `test_integration_rag`, `test_chat_research_runs`, `test_sql_rag_pair_eval`,
  `test_routes`): 65 passed.
- Industrial/ratelimit/gate/graph (`test_industrial_deployment_contract`,
  `test_industrial_runtime`, `test_middleware_ratelimit`, `test_chat_gate_eval`,
  `test_chat_llm_path`, `test_langgraph`): 57 passed.
- Real-model 39-case re-run (fresh receipt, same case set and split):

| Slice | Before (2026-11-29) | After (2026-12-01) |
|---|---:|---:|
| Overall | 30/39 (76.9%) | **35/39 (89.7%)** |
| SQL match | 15/15 | 15/15 |
| Edge / refusal | 10/10 | 10/10 |
| Multi-turn | 4/4 | 4/4 |
| Policy RAG | 1/10 | 6/10 |
| development | 20/26 | 23/26 |
| holdout | 10/13 | 12/13 |

Latency P50 48.7 s / P95 54.3 s / max 56.2 s (provider and judge budgets:
draft 300 s, judge 20 s). HTTP errors: 0. 33/39 answers still carry a degraded
flag because the judge times out; 35/39 carry a review flag.

The four remaining failures are all policy RAG: three `policy_content_missing`
and one `uncited_policy_claim` (a retrieval miss that cites the wrong corpus
group). The latter is the only remaining critical case. The receipt is kept
outside Git in the private validation directory.

## Remaining limitations

- The judge still cannot finish inside a low per-dimension budget against this
  provider/model; it is now a review signal, not an answer-discarding gate.
- Retrieval coverage is incomplete: one policy case retrieves the wrong corpus
  group, so citation fails even when the answer is reasonable.
- The 10-case policy set still contains disclaimer/markup evidence lines; the
  grader now treats those as citation-only, but a substantive-content sample
  would be a better acceptance set.
- Provider billing, real admissions quality and an independently identified
  reviewer remain `NOT_MEASURED`.

## Reproduction

```bash
cd /home/dev/projects/gaobao/private-validation
set -a && . ./siliconflow.env && set +a
export GAOBAO_LLM_TIMEOUT_SECONDS=300 GAOBAO_JUDGE_TIMEOUT_SECONDS=20
python3 real_model_eval.py --split all --include-answer \
  --out evidence/final-eval-<stamp>.json
```
