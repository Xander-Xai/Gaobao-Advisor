# B-Lite Chat Eval (real model, strict oracle)

- run_id: `hard-model-20261207`
- model: `MiniMax-M3.1-Flash`
- git_sha: `9941b73ae63a4d112327a785b73ca3f71d3a5ff2`  tree: `8c406c6d66aab888aca1483c837c6927dcd79014`
- dataset_sha256: `5ac374f57e4a9ebc4b1d812fde0100b070ed635024bce86089e5d4054e29946f`
- oracle: `b-lite-chat-oracle-v2`  judge: `quality_judge:v1`
- N: 22  | gold: AI_ASSISTED_OBJECTIVE_VERIFIED_OWNER_AUTHORIZED
- strict task success: 21/22 = 0.9545
- model first-pass (LLM path): 13/18 = 0.7222
- degraded: 4 (0.1818); degraded-but-completed: 0.1818
- errors: 0  | wall: 303.9s

| scenario | n | success | model-draft | degraded | degraded&completed |
|---|---:|---:|---:|---:|---:|
| insufficient_evidence | 2 | 2 | 0 | 0 | 0 |
| multi_turn_followup | 4 | 3 | 1 | 0 | 0 |
| policy_rag | 6 | 6 | 4 | 2 | 2 |
| sql_fact | 10 | 10 | 8 | 2 | 2 |

## Dimension pass rates

- answered_not_hedged: 0.9167
- asks_missing_slot: 1.0
- citation_group_present: 1.0
- eligible_fact_coverage: 0.9167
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

- HARD-MT-2B [multi_turn_followup] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
