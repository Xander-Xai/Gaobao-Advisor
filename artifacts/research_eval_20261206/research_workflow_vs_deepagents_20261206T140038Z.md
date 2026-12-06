# Workflow vs Deep Agents research (paired, synthetic)

- N pairs: 6
- Arm A complete/partial/refusal: 3/2/1
- Arm B complete/partial: 3/2
- contract satisfied A/B: 6/6
- fact hash match: 5/5
- model calls A/B: 0/36
- tokens A/B: 0/171805
- sandbox runs A/B: 0/5
- mean latency A/B: 0.0157s / 34.2s
- quadrants: {'A_contract_B_contract': 6, 'A_contract_B_fail': 0, 'A_fail_B_contract': 0, 'A_fail_B_fail': 0}

| case | kind | A status | B status | fact match | A s | B s | B calls |
|---|---|---|:--:|:--:|---:|---:|---:|
| DYN-01 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0837 | 44.0 | 8 |
| DYN-02 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0027 | 42.64 | 7 |
| DYN-03 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0021 | 37.53 | 7 |
| DYN-04 | partial_missing_year | VERIFIED_PARTIAL_RESEARCH | VERIFIED_PARTIAL_RESEARCH | Y | 0.0021 | 38.19 | 8 |
| DYN-05 | partial_missing_year | VERIFIED_PARTIAL_RESEARCH | VERIFIED_PARTIAL_RESEARCH | Y | 0.0019 | 38.73 | 6 |
| DYN-06 | no_data | no_admission_history | no_admission_history | N | 0.0017 | 4.09 | 0 |
