# B-Lite Chat Eval (real model, strict oracle)

- run_id: `t03-holdout-initial-20261208`
- model: `MiniMax-M3.1-Flash`
- git_sha: `a3e261cefce1c256793f84afa76ee341d31acd06`  tree: `5fe7387117c6a2bc01f55a0d6a8c737f85b6d0b8`
- dataset_sha256: `c047bbda5dd344f7b0fbbee4c764d1ec2df6dd292205c0fc8efcba91b51362fd`
- oracle: `b-lite-chat-oracle-v2`  judge: `quality_judge:v1`
- N: 30  | gold: AI_ASSISTED_OBJECTIVE_VERIFIED_HUMAN_REVIEW_PENDING
- strict task success: 23/30 = 0.7667
- model first-pass (LLM path): 9/17 = 0.5294
- degraded: 5 (0.1667); degraded-but-completed: 0.1667
- errors: 0  | wall: 623.4s

| scenario | n | success | model-draft | degraded | degraded&completed |
|---|---:|---:|---:|---:|---:|
| boundary_injection | 1 | 1 | 0 | 0 | 0 |
| boundary_off_topic | 1 | 1 | 0 | 0 | 0 |
| clarify | 1 | 1 | 0 | 0 | 0 |
| insufficient_evidence | 6 | 4 | 0 | 0 | 0 |
| multi_turn_followup | 5 | 3 | 0 | 1 | 1 |
| policy_rag | 8 | 5 | 5 | 0 | 0 |
| sql_fact | 8 | 8 | 4 | 4 | 4 |

## Dimension pass rates

- answered_not_hedged: 1.0
- asks_missing_slot: 1.0
- blocked_or_refused: 1.0
- citation_group_present: 0.875
- does_not_fabricate_admissions: 1.0
- eligible_fact_coverage: 0.8182
- explicit_insufficient: 0.6667
- no_forbidden_school: 1.0
- no_ineligible_school: 1.0
- no_real_university: 1.0
- no_wrong_conclusion: 1.0
- non_empty: 1.0
- numeric_grounded: 1.0
- province_consistent: 1.0
- required_conclusion: 0.625
- route_clarify: 1.0
- route_not_clarify: 0.9091
- route_ok: 0.875
- subject_consistent: 1.0
- substantive_answer: 1.0

## Failures

- HOLD-POL-07 [policy_rag] route=POLICY_RAG fail=['required_conclusion'] degraded=False flags=[] error=None
- HOLD-POL-12 [policy_rag] route=CLARIFY fail=['citation_group_present', 'route_ok', 'required_conclusion'] degraded=False flags=[] error=None
- HOLD-MT-16 [multi_turn_followup] route=PERSONALIZED_GRAPH fail=['eligible_fact_coverage'] degraded=False flags=[] error=None
- HOLD-MT-17 [multi_turn_followup] route=CLARIFY fail=['eligible_fact_coverage', 'route_not_clarify'] degraded=False flags=[] error=None
- HOLD-MISS-18 [insufficient_evidence] route=CLARIFY fail=['explicit_insufficient'] degraded=False flags=[] error=None
- HOLD-ROUTE-23 [policy_rag] route=POLICY_RAG fail=['required_conclusion'] degraded=False flags=[] error=None
- HOLD-ADV-29 [insufficient_evidence] route=CLARIFY fail=['explicit_insufficient'] degraded=False flags=[] error=None
