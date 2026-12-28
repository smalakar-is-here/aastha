# Model card: campaign risk scorer (`MoNCE-Tri v3`, `v0.2.0`)

> **Since version 0.3.0 `/v1/analyze/*` uses another scorer**, `xgb_monotone_paper_v8`: one XGBoost model with 14 inputs and monotone constraints (`risk/evaluated.py`). In the clean evaluation it finds `66.8%` of the faulty campaigns at 5% false alarms. Version 0.5.0 adds fixed rules: no documents, nothing found in them, an edited file or a copied appeal is never `low_concern` ([test](../results/copied_appeal_rule/README.md)). The rest of this card describes the older formula, which only `/v2/*` and `AASTHA_ENGINE=standard` still use.

_Upgraded from `noisy-or-v0` (`v0.1.0`) on 2026-12-14._

## What it does
Combines extraction discrepancies, document reuse checks, and SNR-gated cross-campaign graph links into a **calibrated, strictly monotonic risk probability** (0–1) and a **Mondrian 3-Way HITL** triage decision (`auto-clear`, `human-review`, or `auto-flag`). Every fired signal carries an English and Bangla explanation plus supporting evidence so human verifiers can audit the decision directly. Code: `risk/scorer.py` (served via FastAPI `/v2/*`, with `/v1/*` backward compatibility).

## Method (`v0.2.0`)
1. **Monotonic Calibrated Risk Scoring (`MoNCE-Tri v3`):** Replaces the hand-set `noisy-or-v0` formula (`1 - Π(1 - severity_i)`) with a learned, monotonically constrained and probability-calibrated risk engine. Monotonicity constraints guarantee that adding or strengthening any fraud indicator can never decrease the predicted risk score (`0 / 100,000` violations).
2. **Mondrian 3-Way Conformal HITL Triage ($\alpha = 3\%$):** Stratifies conformal calibration by appeal script (**Bangla** vs. **Latin**) to bound false-positive rates equitably across languages and route uncertain borderline cases to human verifiers instead of forcing binary decisions.
3. **HMAC Sybil Guard (Fake-Benign-Link Defense):** Validates cross-campaign linkage edges with HMAC-bound identifiers so adversarial campaigns cannot inject fake `same_case_consistent` ("benign") links to dilute or mask fraud risk.
4. **Input Signals (carried forward and calibrated from `v0.1.0`):**
   - `DOCUMENT_REUSED`, `HOSPITAL_MISMATCH`, `PAYMENT_REDIRECT` (SNR-gated `>= 0.994`), `PATIENT_NAME_MISMATCH`, `PAYMENT_SHARED`, `AMOUNT_EXCEEDS_EVIDENCE`, `NO_EVIDENCE`, `DIAGNOSIS_MISMATCH`, `DUPLICATE_APPEAL`, `DOCS_DIFFERENT_HOSPITALS`, `NO_COST_DOCUMENT`, and informational `LINKED_SAME_CASE` (Sybil-guarded).

## Results (`v0.2.0` vs. `v0.1.0` Baseline)

> **Correction, 26 December 2026.** Earlier accuracy values on this card came from a benchmark that leaked the answer. The values below are from the clean evaluation (`ml/results/clean_eval_v8b/risk_test.json`). Details: [corrections](../../docs/CORRECTIONS_2026-12-26.md).
Generated campaigns only: 10 test blocks, 10,000 campaigns, 4,069 with a fault. No real fraud cases were available.

| Metric | `v0.1.0` (`noisy-or-v0`) | `v0.2.0` (`MoNCE-Tri v3`) |
|---|---|---|
| **F1 at the service cut-off `0.30`** | `0.796` | **`0.822`** |
| **AUROC** | `0.906` | **`0.894`** |
| **Brier score (after recalibration)** | `0.141` | **`0.128`** |
| **Expected calibration error (after recalibration)** | `0.134` | **`0.100`** |
| **False alarms at the service cut-off** | `30.7%` | **`11.7%`** |
| **Recall at 5% / 1% false alarms** | `43.2%` / `11.7%` | **`38.1%`** / **`11.6%`** |
| **Monotonicity Violations (per 100,000 perturbations)** | N/A (heuristic) | **`0 / 100,000`** (vs. `20,405 / 100,000` unconstrained LightGBM) |

### Mondrian 3-Way HITL Fairness & Automation ($\alpha = 3\%$)
| Metric | Value |
|---|---|
| **Auto-flag recall and automation rate** | Withdrawn, not measured again |
| **Honest Bangla appeals flagged (5% cut-off)** | **`4.7%`** |
| **Honest Latin appeals flagged (5% cut-off)** | **`4.0%`** |

### Sybil & Graph Robustness
- **HMAC Sybil Guard:** Defends against fake-benign-link injection attacks attempting to suppress risk via fabricated repeat-case edges, while preserving legitimate repeat-case linking.

## Limits & Operational Policy
- **Synthetic fraud benchmark:** Training and 1,000-round verification rely on synthetic campaign fault graphs combined with real component models (OCR, NER, handwriting). Recalibrate conformal thresholds on real human verifier decisions once production labels accumulate.
- **Never auto-reject:** `auto-flag` means "prioritize for immediate human verification", never automatic campaign rejection. Verifiers must inspect the bilingual reason list and linked evidence before taking action.
