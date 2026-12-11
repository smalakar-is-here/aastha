# Pipeline evaluation (rules-v0, rules-v0)

1000 synthetic campaigns, seed 7. 596 clean.

## Triage (faulty campaign -> Review/High)
precision 0.404 · recall 1.0 · F1 0.576 · false-positive rate on clean 0.998

## Per fault
| fault | P | R | F1 | n |
|---|---|---|---|---|
| hospital_mismatch | 0.505 | 1.0 | 0.671 | 52 |
| amount_inflated | 1.0 | 1.0 | 1.0 | 54 |
| name_mismatch | 0.077 | 0.54 | 0.135 | 63 |
| diagnosis_mismatch | 0.495 | 0.879 | 0.634 | 58 |
| doc_reuse | 0.059 | 1.0 | 0.112 | 59 |
| payment_shared | 0.92 | 0.708 | 0.8 | 65 |
| duplicate_appeal | 0.066 | 0.623 | 0.12 | 53 |

## Legit repeat campaigns: {'n': 54, 'linked_correctly': 54, 'wrongly_flagged': 54}

## Extraction accuracy by language
| lang | n | hospital | amount | illness | name | phone |
|---|---|---|---|---|---|---|
| bn | 404 | 1.0 | 1.0 | 0.99 | 1.0 | 1.0 |
| banglish | 207 | 1.0 | 1.0 | 0.99 | 0.0 | 1.0 |
| en | 336 | 1.0 | 1.0 | 0.997 | 0.497 | 1.0 |