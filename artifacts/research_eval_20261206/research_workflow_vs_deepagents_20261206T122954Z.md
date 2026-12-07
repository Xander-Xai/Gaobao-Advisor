# Workflow vs Deep Agents research (paired, synthetic)

- N pairs: 6
- Arm A complete/partial/refusal: 3/2/1
- Arm B complete/partial: 3/2
- contract satisfied A/B: 6/6
- fact hash match: 5/5
- model calls A/B: 0/35
- tokens A/B: 0/162250
- sandbox runs A/B: 0/5
- mean latency A/B: 0.0164s / 31.35s
- quadrants: {'A_contract_B_contract': 6, 'A_contract_B_fail': 0, 'A_fail_B_contract': 0, 'A_fail_B_fail': 0}

| case | kind | A status | B status | fact match | A s | B s | B calls |
|---|---|---|:--:|:--:|---:|---:|---:|
| DYN-01 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0875 | 34.38 | 8 |
| DYN-02 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0025 | 24.26 | 7 |
| DYN-03 | complete | VERIFIED_RESEARCH | VERIFIED_RESEARCH | Y | 0.0022 | 38.42 | 7 |
| DYN-04 | partial_missing_year | VERIFIED_PARTIAL_RESEARCH | VERIFIED_PARTIAL_RESEARCH | Y | 0.0023 | 59.1 | 8 |
| DYN-05 | partial_missing_year | VERIFIED_PARTIAL_RESEARCH | VERIFIED_PARTIAL_RESEARCH | Y | 0.0021 | 27.83 | 5 |
| DYN-06 | no_data | no_admission_history | no_admission_history | N | 0.0019 | 4.13 | 0 |
