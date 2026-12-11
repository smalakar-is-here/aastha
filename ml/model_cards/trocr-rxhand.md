# Model card: handwritten prescription word reader (`trocr-small-rxhand-v1`)

## What it does
It reads one cropped handwritten word, in English or Latin script as written on Bangladeshi prescriptions, and returns the text with a confidence score. It runs in `document_ai/handwriting.py` (`read_words`), through `POST /v1/documents/handwriting`.

## Model
- Base: `microsoft/trocr-small-handwritten` (vision encoder + text decoder, MIT licence).
- Decoding: beam search with 4 beams, at most 24 new tokens. Confidence = `exp(sequence score)`.
- Lexicon snapping: the output is replaced by the closest training-vocabulary word **only if** the rapidfuzz ratio is ≥ 88 (`lexicon_match` field). The 1,440-word lexicon is in `lexicon.json`.
- Weights: `ml/models/trocr_rxhand/`.

## Training data
- **RxHandBD** (Zenodo 18478741, MIT): 5,578 handwritten prescription word images, 1,559 distinct words.
- Split: train 4,017 / val 446 / test 1,115. Only 61% of test words also occur in train, so the test set mostly checks reading, not memorising.

## Training setup
- AdamW, lr 3e-5, weight decay 0.01, linear warm-up (6%) then decay.
- Effective batch 16 (gradient accumulation), mixed precision, 20 epochs, seed 0.
- Best checkpoint picked by validation CER.
- TrOCR-base did not fit in the free GPU memory on the shared VM, so the small model is used.
- Code: `ml/experiments/kaggle/hw-trocr-rxhand/run.py`.

## Results (test set, 1,115 words)
| | exact match | CER | exact after always snapping to lexicon |
|---|---|---|---|
| zero-shot TrOCR-small | 0.173 | 0.512 | 0.261 |
| **fine-tuned** | **0.536** | **0.237** | 0.452 |
| EasyOCR baseline | ≈0.01 | | |

Snapping every word to the lexicon *hurts* (0.452 < 0.536), because 39% of test words are not in it. That is why the service only snaps on very close matches.

Source: `ml/results/handwriting/hw_trocr_small_full/hw_trocr_rxhand.json`.

## Limits
- About half of words are read exactly. CER 0.24 means roughly one character in four is wrong. Show the image next to the reading. Never act on the reading alone.
- One seed only.
- Doesn't read Bangla-script handwriting. Expects one word per crop.
