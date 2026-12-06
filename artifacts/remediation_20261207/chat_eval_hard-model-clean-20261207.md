# B-Lite Chat Eval (real model, strict oracle)

- run_id: `hard-model-clean-20261207`
- model: `MiniMax-M3.1-Flash`
- git_sha: `d0528b8f6a67794fc4f6381c45951244842b7016`  tree: `be61de4703016750f48fa53babd2ab1a21f5318d`
- dataset_sha256: `5ac374f57e4a9ebc4b1d812fde0100b070ed635024bce86089e5d4054e29946f`
- oracle: `b-lite-chat-oracle-v2`  judge: `quality_judge:v1`
- N: 22  | gold: AI_ASSISTED_OBJECTIVE_VERIFIED_OWNER_AUTHORIZED
- strict task success: 22/22 = 1.0
- model first-pass (LLM path): 16/18 = 0.8889
- degraded: 2 (0.0909); degraded-but-completed: 0.0909
- errors: 0  | wall: 298.9s

| scenario | n | success | model-draft | degraded | degraded&completed |
|---|---:|---:|---:|---:|---:|
| insufficient_evidence | 2 | 2 | 0 | 0 | 0 |
| multi_turn_followup | 4 | 4 | 2 | 0 | 0 |
| policy_rag | 6 | 6 | 6 | 0 | 0 |
| sql_fact | 10 | 10 | 8 | 2 | 2 |

## Dimension pass rates

- answered_not_hedged: 1.0
- asks_missing_slot: 1.0
- citation_group_present: 1.0
- eligible_fact_coverage: 1.0
- explicit_insufficient: 1.0
- no_forbidden_school: 1.0
- no_ineligible_school: 1.0
- no_wrong_conclusion: 1.0
- numeric_grounded: 1.0
- province_consistent: 1.0
- required_conclusion: 1.0
- route_clarify: 1.0
- route_not_clarify: 1.0
- route_ok: 1.0
- subject_consistent: 1.0
- substantive_answer: 1.0

## Failures

(none)
