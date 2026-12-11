# OCR: EasyOCR vs Tesseract (2026-12-09)

**Benchmark** ([eval_ocr.py](../../scripts/eval_ocr.py)): rendered cost estimates with known hospital, patient and total, in English and Bangla, at three qualities: clean, scan (slight rotation, blur, JPEG) and phone photo (stronger blur, downscaling, low JPEG quality). 40 documents per cell. Each image goes through OCR and then field extraction. On the true text, extraction scores 100% in every cell, so every loss below comes from OCR.

> **Correction:** the first Bangla run (folders `easyocr/`, `tesseract/`) is **invalid**. Noto Sans Bengali has no `:` or `,` glyphs, so the test images showed empty boxes where the punctuation should be, and OCR was blamed for the missing commas. The renderer now draws Bangla runs with Noto Sans Bengali and punctuation and Latin text with DejaVu, the way real printed bills look. Valid Bangla results are in `*_bn_v2/`.

## Final numbers (after the extraction fixes)

| | EasyOCR hospital / amount / name | Tesseract hospital / amount / name |
|---|---|---|
| en clean | 0.975 / 1.0 / 0.8 | 0.975 / 1.0 / 1.0 |
| en scan | 0.95 / 0.925 / 1.0 | 0.95 / 1.0 / 1.0 |
| en photo | 0.95 / 1.0 / 1.0 | 0.925 / 1.0 / 1.0 |
| **bn clean** | 1.0 / **0.95** / 1.0 | 1.0 / 0.90 / 0.975 |
| **bn scan** | 1.0 / **0.90** / 1.0 | 1.0 / 0.825 / 1.0 |
| **bn photo** | 1.0 / **0.95** / 1.0 | 1.0 / 0.875 / 1.0 |

Character error rate: EasyOCR en 1–2% and bn 3.5–4.5%; Tesseract en 2–7% and bn 3–8%. Speed on the loaded VM: EasyOCR about 6 s/doc (GPU, shared), Tesseract 3.8 s/doc (one CPU thread).

## Decision
**EasyOCR is the primary engine.** It is the best or tied on Bangla amounts and names across all qualities. Tesseract stays available (`AASTHA_OCR_BACKEND=tesseract`) as a fallback or second opinion.

## Fixes made along the way (all kept, all tested)
1. **`normalize()` collapsed newlines**, so line logic (letterheads, item lines, total line) never ran. It now keeps line breaks.
2. **Bill arithmetic check** (`reconcile_bill`): OCR loses or misreads lakh-grouping commas, reading them as ০, 7, `[`, or a **space** on blurry images. For each amount we try the readings with the commas restored at BD grouping positions, and pick the combination where **items add up to the total**. On blurry Bangla bills this took amounts from about 48% to 90–95%. A space only counts as a lost comma if the result is a valid grouping, so "x8 2,000" stays 2,000. The same check can flag bills whose items don't add up (possible tampering).
3. **Fuzzy hospital matching**: `token_set_ratio` matched "National Institute" to any "National … Institute". It now uses a strict ratio plus a prefix ratio for names cut off at the page edge, with the letterhead lines tried first. Hospitals are at 93–100%.

## Remaining gaps
- Handwriting: [eval_handwriting.py](../../scripts/eval_handwriting.py) is running on RxHandBD and Doctor's Prescription BD.
- These are rendered documents. Real phone photos of real bills (stamps, tables, folds) will be harder, so a small real test set is needed.

## VM lessons
- Tesseract with more than one thread **hangs** on the oversubscribed VM: 1 thread takes 1.2 s, 4 threads take 408 s. The backend now forces `OMP_THREAD_LIMIT=1`.
- The PyPI `xgboost` wheel (CUDA build) crashes on the MIG slice even with `device=cpu`. The venv now uses the official CPU-only `xgboost-cpu` 3.4.1.
