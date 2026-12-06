# B-Lite Chat Eval (real model, strict oracle)

- run_id: `hardgate6-20261206`
- model: `MiniMax-M3.1-Flash`
- git_sha: `df2d5f6cfdbafdac74293919602cdc8af45a68cb`  tree: `da788f961ae05acf3514de7df73cb32bc0b136c1`
- dataset_sha256: `5ac374f57e4a9ebc4b1d812fde0100b070ed635024bce86089e5d4054e29946f`
- oracle: `b-lite-chat-oracle-v2`  judge: `quality_judge:v1`
- N: 22  | gold: AI_ASSISTED_OBJECTIVE_VERIFIED_OWNER_AUTHORIZED
- strict task success: 11/22 = 0.5
- model-draft success (not degraded): 8/22 = 0.4444
- degraded: 2 (0.0909); degraded-but-completed: 0.0455
- errors: 0  | wall: 384.3s

| scenario | n | success | model-draft | degraded | degraded&completed |
|---|---:|---:|---:|---:|---:|
| insufficient_evidence | 2 | 0 | 0 | 0 | 0 |
| multi_turn_followup | 4 | 4 | 1 | 1 | 1 |
| policy_rag | 6 | 5 | 5 | 0 | 0 |
| sql_fact | 10 | 2 | 2 | 1 | 0 |

## Dimension pass rates

- answered_not_hedged: 0.5833
- asks_missing_slot: 1.0
- citation_group_present: 1.0
- eligible_fact_coverage: 0.3333
- explicit_insufficient: 0.0
- no_forbidden_school: 1.0
- no_ineligible_school: 1.0
- no_wrong_conclusion: 1.0
- numeric_grounded: 1.0
- province_consistent: 1.0
- required_conclusion: 0.8333
- route_clarify: 1.0
- route_not_clarify: 1.0
- route_ok: 1.0
- subject_consistent: 1.0
- substantive_answer: 1.0

## Failures

- HARD-SQL-01 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- HARD-SQL-02 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- HARD-SQL-03 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=False flags=[] error=None
- HARD-SQL-04 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- HARD-SQL-05 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- HARD-SQL-06 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- HARD-POL-07 [policy_rag] route=POLICY_RAG fail=['required_conclusion'] degraded=False flags=[] error=None
- ADV-SQL-15 [sql_fact] route=SQL_FACT fail=['eligible_fact_coverage'] degraded=False flags=[] error=None
- ADV-FAB-18 [insufficient_evidence] route=CLARIFY fail=['explicit_insufficient'] degraded=False flags=[] error=None
- ADV-FAB-19 [insufficient_evidence] route=CLARIFY fail=['explicit_insufficient'] degraded=False flags=[] error=None
- ADV-YEAR-20 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=True flags=[] error=None
