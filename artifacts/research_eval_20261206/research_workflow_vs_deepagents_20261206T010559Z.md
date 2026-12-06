# Workflow vs Deep Agents research (paired, synthetic)

- N pairs: 12
- Arm A complete/partial/refusal: 10/1/1
- Arm B complete/partial: 10/1
- contract satisfied A/B: 12/12
- fact hash match: 11/11
- model calls A/B: 0/77
- tokens A/B: 0/361573
- sandbox runs A/B: 0/11
- mean latency A/B: 0.0098s / 32.25s
- quadrants: {'A_contract_B_contract': 12, 'A_contract_B_fail': 0, 'A_fail_B_contract': 0, 'A_fail_B_fail': 0}

| case | kind | A status | B status | fact match | A s | B s | B calls |
|---|---|---|:--:|:--:|---:|---:|---:|
| RES-001 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0943 | 26.29 | 8 |
| RES-002 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0026 | 48.35 | 7 |
| RES-003 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0022 | 23.65 | 6 |
| RES-004 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.002 | 30.13 | 7 |
| RES-005 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0021 | 30.21 | 7 |
| RES-006 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.002 | 36.28 | 5 |
| RES-007 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.002 | 24.24 | 8 |
| RES-008 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.002 | 32.22 | 8 |
| RES-009 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.002 | 33.35 | 7 |
| RES-010 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0024 | 49.76 | 6 |
| RES-011 | partial_missing_year | VERIFIED_PARTIAL_RESEARCH | VERIFIED_PARTIAL_RESEARCH | Y | 0.0023 | 46.46 | 8 |
| RES-012 | no_data | no_admission_history | no_admission_history | N | 0.0019 | 6.09 | 0 |
