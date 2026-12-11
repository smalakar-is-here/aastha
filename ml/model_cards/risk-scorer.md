# Model card: campaign risk scorer (`noisy-or-v0`)

## What it does
It combines the warning signals from extraction, document checks and case linking into one risk score (0–1) and a level: **low** below 0.3, **review** 0.3–0.6, **high** 0.6 and above. Every signal carries an English and a Bangla reason plus its evidence, so a verifier can see why. Code: `risk/scorer.py`.

## Method
A hand-set noisy-OR: `risk = 1 − Π(1 − severity_i)`. Independent warnings add up, but the score never exceeds 1. There is nothing to train. Signals and their severities:

| signal | severity |
|---|---|
| DOCUMENT_REUSED (same document in another campaign) | 0.85 |
| HOSPITAL_MISMATCH (appeal vs documents) | 0.7 |
| PAYMENT_REDIRECT | 0.65 |
| PATIENT_NAME_MISMATCH | 0.6 |
| PAYMENT_SHARED | 0.6 |
| AMOUNT_EXCEEDS_EVIDENCE | 0.4 + 0.2·(ratio − 1), capped at 0.9 |
| NO_EVIDENCE (no documents) | 0.5 |
| DIAGNOSIS_MISMATCH | 0.5 |
| DUPLICATE_APPEAL | 0.35 |
| DOCS_DIFFERENT_HOSPITALS | 0.3 |
| NO_COST_DOCUMENT | 0.25 |
| LINKED_SAME_CASE (legitimate repeat) | 0.0, shown for information only |

## Results (1,000 synthetic campaigns, 583 clean, `ml/results/vm/results/eval_v7/report.md`)
Triage means a faulty campaign gets level review or high:
- **precision 0.962, recall 0.981, F1 0.971**
- false-positive rate on clean campaigns **2.7%**

| fault | P | R | F1 |
|---|---|---|---|
| hospital_mismatch | 1.0 | 1.0 | 1.0 |
| amount_inflated | 1.0 | 1.0 | 1.0 |
| doc_reuse | 0.938 | 1.0 | 0.968 |
| payment_shared | 0.933 | 1.0 | 0.966 |
| name_mismatch | 0.923 | 0.984 | 0.952 |
| duplicate_appeal | 0.908 | 1.0 | 0.952 |
| diagnosis_mismatch | 0.889 | 0.851 | 0.870 |

- All 61 legitimate repeat campaigns were linked correctly, but 8 of them were still flagged for review.

## Limits
- The severities were set by hand and tuned on synthetic data, so they are not calibrated probabilities. Calibrate on verifier decisions once real cases exist.
- Noisy-OR assumes the signals are independent, but some are correlated (a reused document often also means a name mismatch), which can inflate the score.
- **Never auto-reject.** "High" means "look at this first". The reasons list is the part a verifier should read.
