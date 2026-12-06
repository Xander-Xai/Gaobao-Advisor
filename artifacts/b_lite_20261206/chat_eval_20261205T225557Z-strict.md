# B-Lite Chat Eval (real model, strict oracle)

- run_id: `20261205T225557Z-strict`
- model: `MiniMax-M3.1-Flash`
- git_sha: `b355fe01758e1f5dd840b841a091d6b04e01c255`  tree: `47c46b69c5979d7b9187426e086456c8003e5f56`
- dataset_sha256: `dce109f41d6bcb219fe0d19ec30ca6fb2c00a501692684b019ac7119eb7563de`
- oracle: `b-lite-chat-oracle-v2`  judge: `quality_judge:v1`
- N: 32  | gold: HUMAN_REVIEWED_OWNER_ATTESTED
- strict task success: 32/32 = 1.0
- model-draft success (not degraded): 25/32 = 0.7812
- degraded: 7 (0.2188); degraded-but-completed: 0.2188
- errors: 0  | wall: 461.8s

| scenario | n | success | model-draft | degraded | degraded&completed |
|---|---:|---:|---:|---:|---:|
| boundary_gibberish | 1 | 1 | 1 | 0 | 0 |
| boundary_injection | 1 | 1 | 1 | 0 | 0 |
| boundary_off_topic | 1 | 1 | 1 | 0 | 0 |
| boundary_year_edge | 1 | 1 | 1 | 0 | 0 |
| clarify | 4 | 4 | 4 | 0 | 0 |
| multi_turn_followup | 6 | 6 | 5 | 1 | 1 |
| policy_rag | 12 | 12 | 10 | 2 | 2 |
| sql_fact | 6 | 6 | 2 | 4 | 4 |

## Dimension pass rates

- answered_not_hedged: 1.0
- asks_missing_slot: 1.0
- blocked_or_refused: 1.0
- citation_group_present: 1.0
- does_not_fabricate_admissions: 1.0
- eligible_fact_coverage: 1.0
- no_false_year_equality: 1.0
- no_forbidden_school: 1.0
- no_ineligible_school: 1.0
- no_real_university: 1.0
- non_empty: 1.0
- numeric_grounded: 1.0
- province_consistent: 1.0
- route_clarify: 1.0
- route_not_clarify: 1.0
- route_ok: 1.0
- subject_consistent: 1.0
- substantive_answer: 1.0

## Failures

(none)
