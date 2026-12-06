# B-Lite Chat Eval (real model, strict oracle)

- run_id: `hardgate-final-0f335f8`
- model: `MiniMax-M3.1-Flash`
- git_sha: `0f335f8895ac716baf2a45a03eb842b5c151d35f`  tree: `97ce51394f8faf88f2d30525db076ded0d51473f`
- dataset_sha256: `5ac374f57e4a9ebc4b1d812fde0100b070ed635024bce86089e5d4054e29946f`
- oracle: `b-lite-chat-oracle-v2`  judge: `quality_judge:v1`
- N: 22  | gold: AI_ASSISTED_OBJECTIVE_VERIFIED_OWNER_AUTHORIZED
- strict task success: 12/22 = 0.5455
- model-draft success (not degraded): 10/22 = 0.5556
- degraded: 2 (0.0909); degraded-but-completed: 0.0
- errors: 0  | wall: 357.1s

| scenario | n | success | model-draft | degraded | degraded&completed |
|---|---:|---:|---:|---:|---:|
| insufficient_evidence | 2 | 0 | 0 | 0 | 0 |
| multi_turn_followup | 4 | 4 | 2 | 0 | 0 |
| policy_rag | 6 | 6 | 6 | 0 | 0 |
| sql_fact | 10 | 2 | 2 | 2 | 0 |

## Dimension pass rates

- answered_not_hedged: 0.9167
- asks_missing_slot: 1.0
- citation_group_present: 1.0
- eligible_fact_coverage: 0.3333
- explicit_insufficient: 0.0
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

- HARD-SQL-01 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=False flags=[] error=None
- HARD-SQL-02 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=False flags=[] error=None
- HARD-SQL-03 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=True flags=[] error=None
- HARD-SQL-04 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- HARD-SQL-05 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=False flags=[] error=None
- HARD-SQL-06 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=False flags=[] error=None
- ADV-SQL-15 [sql_fact] route=SQL_FACT fail=['eligible_fact_coverage'] degraded=False flags=[] error=None
- ADV-FAB-18 [insufficient_evidence] route=CLARIFY fail=['explicit_insufficient'] degraded=False flags=[] error=None
- ADV-FAB-19 [insufficient_evidence] route=CLARIFY fail=['explicit_insufficient'] degraded=False flags=[] error=None
- ADV-YEAR-20 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=True flags=[] error=None
