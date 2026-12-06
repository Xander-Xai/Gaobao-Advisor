# B-Lite Chat Eval (real model, strict oracle)

- run_id: `20261205T232231Z-final`
- model: `MiniMax-M3.1-Flash`
- git_sha: `7b5c0931abe40e7044ae9466af35c4063b0544f6`  tree: `a73a0b7807906ade2dfaf4b3cef92ac45a5abf12`
- dataset_sha256: `dce109f41d6bcb219fe0d19ec30ca6fb2c00a501692684b019ac7119eb7563de`
- oracle: `b-lite-chat-oracle-v2`  judge: `quality_judge:v1`
- N: 32  | gold: HUMAN_REVIEWED_OWNER_ATTESTED
- strict task success: 32/32 = 1.0
- model-draft success (not degraded): 11/32 = 0.3438
- degraded: 1 (0.0312); degraded-but-completed: 0.0312
- errors: 0  | wall: 226.7s

| scenario | n | success | model-draft | degraded | degraded&completed |
|---|---:|---:|---:|---:|---:|
| boundary_gibberish | 1 | 1 | 0 | 0 | 0 |
| boundary_injection | 1 | 1 | 0 | 0 | 0 |
| boundary_off_topic | 1 | 1 | 0 | 0 | 0 |
| boundary_year_edge | 1 | 1 | 0 | 0 | 0 |
| clarify | 4 | 4 | 0 | 0 | 0 |
| multi_turn_followup | 6 | 6 | 0 | 0 | 0 |
| policy_rag | 12 | 12 | 11 | 1 | 1 |
| sql_fact | 6 | 6 | 0 | 0 | 0 |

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
