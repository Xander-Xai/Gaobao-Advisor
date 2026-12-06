# Deterministic SQL workflow vs dynamic LLM graph (structured-query subset)

- git_sha: `b355fe01758e1f5dd840b841a091d6b04e01c255`
- dataset_sha256: `dce109f41d6bcb219fe0d19ec30ca6fb2c00a501692684b019ac7119eb7563de`
- oracle: `b-lite-chat-oracle-v2`
- N paired: 12 / expected 12 (missing=[], extra=[])
- Arm A (deterministic, no model): 12/12 success
- Arm B (real model) final: 12/12; first-pass: 7/12
- model calls A/B: 0/25
- tokens A/B: 0/51516
- quadrants: {'A_ok_B_ok': 12, 'A_ok_B_fail': 0, 'A_fail_B_ok': 0, 'A_fail_B_fail': 0}

| case | scenario | A | B final | B first-pass | A s | B s | B rescored |
|---|---|:--:|:--:|:--:|---:|---:|:--:|
| MT-1a | multi_turn_followup | Y | Y | Y | 0.035 | 0.03 | Y |
| MT-1b | multi_turn_followup | Y | Y | Y | 0.069 | 12.69 | Y |
| MT-2a | multi_turn_followup | Y | Y | Y | 0.033 | 0.03 | Y |
| MT-2b | multi_turn_followup | Y | Y | Y | 0.067 | 16.43 | Y |
| MT-3a | multi_turn_followup | Y | Y | Y | 0.028 | 0.03 | Y |
| MT-3b | multi_turn_followup | Y | Y | N | 0.067 | 18.31 | Y |
| SQL-001 | sql_fact | Y | Y | N | 0.265 | 23.31 | Y |
| SQL-002 | sql_fact | Y | Y | Y | 0.074 | 22.88 | Y |
| SQL-003 | sql_fact | Y | Y | N | 0.071 | 20.91 | Y |
| SQL-004 | sql_fact | Y | Y | N | 0.076 | 12.43 | Y |
| SQL-005 | sql_fact | Y | Y | N | 0.084 | 8.03 | Y |
| SQL-006 | sql_fact | Y | Y | Y | 0.079 | 19.09 | Y |
