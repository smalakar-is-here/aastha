# Model card: handwritten prescription word reader (`CW-ALG v3 + TrOCR RxHand`, `v0.2.0`)

_Upgraded from `trocr-small-rxhand-v1` (`v0.1.0`) on 2026-12-14._

## What it does
Reads cropped handwritten English/Latin-script words from Bangladeshi medical prescriptions and returns the decoded word, calibrated confidence, adaptive lexicon gating decision (`CW-ALG v3`), and a **3-Way Selective Triage** label (`auto-accept`, `human-verify`, or `escalate`). Runs in `document_ai/handwriting.py` (`read_words`), served via `POST /v1/documents/handwriting` and upgraded `/v2/*` endpoints.

## Model & `v0.2.0` Upgrades
- **Vision-Language Backbone:** `microsoft/trocr-small-handwritten` (fine-tuned; MIT license). TrOCR-small is selected to fit within the shared MIG 1g.18gb VRAM budget (~4.5–6.5 GB free, where TrOCR-base hits OOM).
- **Decoding:** Beam search (`4` beams, max `24` new tokens), sequence confidence `exp(sequence score)`.
- **`CW-ALG v3` (Confidence-Weighted Adaptive Lexicon Gating, `v0.2.0`):** Replaces the static `v0.1.0` rapidfuzz `>= 88` snapping heuristic with confidence-weighted adaptive gating over the `1,440`-word prescription lexicon (`lexicon.json`). Prevents destructive snapping on out-of-vocabulary (OOV) terms while recovering noisy in-vocabulary drug and dosage spellings.
- **3-Way Selective Triage (`v0.2.0`):** Routes uncertain or OOV-prone word crops to human verifiers using selective confidence thresholds optimized for Area Under the Risk-Coverage Curve (`AURC`).
- **Weights & Scripts:** `ml/models/trocr_rxhand/`, `ml/experiments/kaggle/hw-trocr-rxhand/run.py`, and `ml/experiments/gpu_vm_pack_v2/`.

## Training Data
- **RxHandBD** (Zenodo `18478741`, MIT): `5,578` handwritten prescription word images across `1,559` distinct words.
- Split: train `4,017` / val `446` / test `1,115`. Only `61%` of test words appear in train (`39%` OOV), testing genuine reading generalization rather than memorization.

## Training Setup
- AdamW, lr `3e-5`, weight decay `0.01`, linear warm-up (`6%`) with decay, effective batch `16` (gradient accumulation), mixed precision, `20` epochs; best checkpoint selected by validation CER.

## Results (`v0.2.0` `CW-ALG v3` vs. `v0.1.0` Baselines)

### `v0.2.0` `CW-ALG v3 + TrOCR RxHand` (`ml/results/sota_1000r/`)
| Regime / Evaluation Mode | Exact Match | CER | OOV Corruption / Yield |
|---|---|---|---|
| **Recurring Prescriptions (`CW-ALG v3`)** | **`65.96%`** | **`20.57%`** | **`6.5%`** OOV corrupt |
| **Cold-Start Prescriptions (`CW-ALG v3`)** | **`63.88%`** | — | **`10.4%`** OOV corrupt |
| **3-Way Selective Triage (@ 80% Coverage)** | **`77.48%`** | **`11.79%`** | `AURC = 0.14543` · **`47.29%`** error catch yield |

### `v0.1.0` Reference Baselines (1,115 test words, `ml/results/handwriting/hw_trocr_small_full/hw_trocr_rxhand.json`)
| Model | Exact Match | CER | Always-Snap Exact |
|---|---|---|---|
| Zero-shot `TrOCR-small` | `17.3%` (`0.173`) | `51.2%` (`0.512`) | `26.1%` (`0.261`) |
| Fine-tuned `TrOCR-small` (`v0.1.0`) | `53.6%` (`0.536`) | `23.7%` (`0.237`) | `45.2%` (`0.452`) |
| EasyOCR baseline | `≈1.0%` (`≈0.01`) | — | — |

Naive always-snap lexicon matching degraded exact match (`45.2% < 53.6%`) due to the `39%` OOV rate. `CW-ALG v3` lifts recurring exact match by **+12.36 pp** (`53.6% -> 65.96%`), lowers CER (`23.7% -> 20.57%`), keeps OOV corruption to `6.5%` (recurring) / `10.4%` (cold-start), and reaches **`77.48%` exact / `11.79%` CER** when deferring the bottom `20%` lowest-confidence words to human review.

## Limits
- **Human-in-the-loop required:** Even at `80%` selective coverage (`11.79%` CER), roughly 1 in 9 characters can still be misread on difficult handwriting. Always render the original word crop beside the decoded text; never act on OCR text alone.
- **Script & crop scope:** Targets English/Latin-script prescription words (standard in Bangladeshi prescriptions), one word per crop; does not read cursive Bangla-script handwriting.
- **Hardware envelope:** Uses `TrOCR-small` due to the shared MIG 1g.18gb VRAM cap; larger backbones remain optional for dedicated GPU environments.
