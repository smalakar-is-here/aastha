# Pipeline evaluation (rules-v0, rules-v0)

1000 synthetic campaigns, seed 7. 583 clean.

## Triage (faulty campaign -> Review/High)
precision 0.911 · recall 0.981 · F1 0.945 · false-positive rate on clean 0.069

## Per fault
| fault | P | R | F1 | n |
|---|---|---|---|---|
| hospital_mismatch | 1.0 | 1.0 | 1.0 | 66 |
| amount_inflated | 1.0 | 1.0 | 1.0 | 68 |
| name_mismatch | 0.923 | 0.984 | 0.952 | 61 |
| diagnosis_mismatch | 0.889 | 0.851 | 0.87 | 47 |
| doc_reuse | 0.923 | 1.0 | 0.96 | 60 |
| payment_shared | 0.932 | 0.982 | 0.957 | 56 |
| duplicate_appeal | 0.702 | 1.0 | 0.825 | 59 |

## Legit repeat campaigns: {'n': 61, 'linked_correctly': 61, 'wrongly_flagged': 13}

## Extraction accuracy by language
| lang | n | hospital | amount | illness | name | phone |
|---|---|---|---|---|---|---|
| bn | 405 | 1.0 | 1.0 | 0.995 | 1.0 | 1.0 |
| banglish | 210 | 1.0 | 1.0 | 0.99 | 1.0 | 1.0 |
| en | 326 | 1.0 | 1.0 | 0.997 | 1.0 | 1.0 |