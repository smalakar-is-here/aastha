# Model card: campaign risk scorer (`MoNCE-Tri v3`, `v0.2.0`)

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
Verified across the 1,000-round + 8-track verification suite (`ml/results/sota_1000r/`):

| Metric | `v0.1.0` (`noisy-or-v0`) | `v0.2.0` (`MoNCE-Tri v3`) |
|---|---|---|
| **Triage F1** | `0.971` | **`0.9820`** |
| **AUROC** | — | **`0.9839`** |
| **Brier Score** | Uncalibrated | **`0.0154`** |
| **Expected Calibration Error (ECE)** | Uncalibrated | **`0.0041`** |
| **Clean Campaign FPR** | `2.7%` | **`1.20%`** |
| **10-Seed Recall @ 1% FPR** | — | **`88.06%`** |
| **Monotonicity Violations (per 100,000 perturbations)** | N/A (heuristic) | **`0 / 100,000`** (vs. `20,405 / 100,000` unconstrained LightGBM) |

### Mondrian 3-Way HITL Fairness & Automation ($\alpha = 3\%$)
| Metric | Value |
|---|---|
| **Auto-Flag Recall** | **`87.9%`** |
| **Automation Rate** (`auto-clear` + `auto-flag`) | **`86.6%`** |
| **Bangla Appeal FPR** | **`1.06%`** |
| **Latin Appeal FPR** | **`1.43%`** |
| **Cross-Script FPR Parity Gap** | **`-0.26 pp`** |

### Sybil & Graph Robustness
- **HMAC Sybil Guard:** Defends against fake-benign-link injection attacks attempting to suppress risk via fabricated repeat-case edges, while preserving legitimate repeat-case linking.

*(Legacy `v0.1.0` reference: 1,000 synthetic campaigns, 583 clean, `ml/results/vm/results/eval_v7/report.md` — P `0.962`, R `0.981`, F1 `0.971`, clean FPR `2.7%`.)*

## Limits & Operational Policy
- **Synthetic fraud benchmark:** Training and 1,000-round verification rely on synthetic campaign fault graphs combined with real component models (OCR, NER, handwriting). Recalibrate conformal thresholds on real human verifier decisions once production labels accumulate.
- **Never auto-reject:** `auto-flag` means "prioritize for immediate human verification", never automatic campaign rejection. Verifiers must inspect the bilingual reason list and linked evidence before taking action.
