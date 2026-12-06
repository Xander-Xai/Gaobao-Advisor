# Workflow vs Deep Agents research (paired, synthetic)

- N pairs: 6
- Arm A complete/partial/refusal: 3/2/1
- Arm B complete/partial: 3/1
- contract satisfied A/B: 6/5
- fact hash match: 4/4
- model calls A/B: 0/30
- tokens A/B: 0/135549
- sandbox runs A/B: 0/4
- mean latency A/B: 0.0159s / 29.36s
- quadrants: {'A_contract_B_contract': 5, 'A_contract_B_fail': 1, 'A_fail_B_contract': 0, 'A_fail_B_fail': 0}

| case | kind | A status | B status | fact match | A s | B s | B calls |
|---|---|---|:--:|:--:|---:|---:|---:|
| DYN-01 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0854 | 34.37 | 7 |
| DYN-02 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0023 | 38.58 | 7 |
| DYN-03 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0021 | 46.11 | 7 |
| DYN-04 | partial_missing_year | VERIFIED_PARTIAL_RESEARCH | VERIFIED_PARTIAL_RESEARCH | Y | 0.0021 | 34.21 | 8 |
| DYN-05 | partial_missing_year | VERIFIED_PARTIAL_RESEARCH | unverified_research | N | 0.0021 | 18.82 | 1 |
| DYN-06 | no_data | no_admission_history | no_admission_history | N | 0.0016 | 4.1 | 0 |
