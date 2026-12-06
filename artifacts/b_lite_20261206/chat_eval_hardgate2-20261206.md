# B-Lite Chat Eval (real model, strict oracle)

- run_id: `hardgate2-20261206`
- model: `MiniMax-M3.1-Flash`
- git_sha: `df2d5f6cfdbafdac74293919602cdc8af45a68cb`  tree: `da788f961ae05acf3514de7df73cb32bc0b136c1`
- dataset_sha256: `5ac374f57e4a9ebc4b1d812fde0100b070ed635024bce86089e5d4054e29946f`
- oracle: `b-lite-chat-oracle-v2`  judge: `quality_judge:v1`
- N: 22  | gold: CANDIDATE_CODING_AGENT_GENERATED
- strict task success: 10/22 = 0.4545
- model-draft success (not degraded): 7/22 = 0.3889
- degraded: 2 (0.0909); degraded-but-completed: 0.0455
- errors: 0  | wall: 326.5s

| scenario | n | success | model-draft | degraded | degraded&completed |
|---|---:|---:|---:|---:|---:|
| insufficient_evidence | 2 | 0 | 0 | 0 | 0 |
| multi_turn_followup | 4 | 4 | 2 | 0 | 0 |
| policy_rag | 6 | 5 | 5 | 0 | 0 |
| sql_fact | 10 | 1 | 0 | 2 | 1 |

## Dimension pass rates

- answered_not_hedged: 0.5
- asks_missing_slot: 1.0
- citation_group_present: 1.0
- eligible_fact_coverage: 0.3333
- explicit_insufficient: 0.0
- no_forbidden_school: 1.0
- no_ineligible_school: 0.9286
- no_wrong_conclusion: 0.8333
- numeric_grounded: 0.75
- province_consistent: 1.0
- required_conclusion: 1.0
- route_clarify: 1.0
- route_not_clarify: 1.0
- route_ok: 1.0
- subject_consistent: 1.0
- substantive_answer: 1.0

## Failures

- HARD-SQL-01 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged', 'numeric_grounded'] degraded=False flags=[] error=None
- HARD-SQL-02 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- HARD-SQL-03 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- HARD-SQL-04 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=False flags=[] error=None
- HARD-SQL-05 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=True flags=[] error=None
- HARD-SQL-06 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- HARD-POL-07 [policy_rag] route=POLICY_RAG fail=['no_wrong_conclusion'] degraded=False flags=[] error=None
- HARD-CTRL-14 [sql_fact] route=PERSONALIZED_GRAPH fail=['numeric_grounded'] degraded=False flags=[] error=None
- ADV-SQL-15 [sql_fact] route=SQL_FACT fail=['eligible_fact_coverage', 'answered_not_hedged'] degraded=False flags=[] error=None
- ADV-FAB-18 [insufficient_evidence] route=CLARIFY fail=['explicit_insufficient'] degraded=False flags=[] error=None
- ADV-FAB-19 [insufficient_evidence] route=CLARIFY fail=['explicit_insufficient'] degraded=False flags=[] error=None
- ADV-YEAR-20 [sql_fact] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage', 'no_ineligible_school', 'answered_not_hedged', 'numeric_grounded'] degraded=False flags=[] error=None
