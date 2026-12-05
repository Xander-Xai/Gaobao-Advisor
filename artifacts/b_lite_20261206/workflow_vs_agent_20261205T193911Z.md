# Workflow vs dynamic LLM graph (structured-query subset)

- N paired: 12
- Arm A (deterministic, no model): 12/12 success
- Arm B (real model) final: 12/12 success; first-pass: 4/12
- quadrants: {'A_ok_B_ok': 12, 'A_ok_B_fail': 0, 'A_fail_B_ok': 0, 'A_fail_B_fail': 0}
- mean latency A: 0.112s vs B: 24.56s

| case | scenario | A | B final | B first-pass | A s | B s |
|---|---|:--:|:--:|:--:|---:|---:|
| SQL-001 | sql_fact | Y | Y | N | 0.304 | 155.1 |
| SQL-002 | sql_fact | Y | Y | N | 0.103 | 16.08 |
| SQL-003 | sql_fact | Y | Y | N | 0.109 | 29.15 |
| SQL-004 | sql_fact | Y | Y | Y | 0.152 | 13.79 |
| SQL-005 | sql_fact | Y | Y | N | 0.098 | 16.08 |
| SQL-006 | sql_fact | Y | Y | N | 0.104 | 19.34 |
| MT-1a | multi_turn_followup | Y | Y | Y | 0.068 | 0.04 |
| MT-1b | multi_turn_followup | Y | Y | N | 0.111 | 14.16 |
| MT-2a | multi_turn_followup | Y | Y | Y | 0.039 | 0.04 |
| MT-2b | multi_turn_followup | Y | Y | N | 0.095 | 13.05 |
| MT-3a | multi_turn_followup | Y | Y | Y | 0.04 | 0.06 |
| MT-3b | multi_turn_followup | Y | Y | N | 0.123 | 17.85 |
