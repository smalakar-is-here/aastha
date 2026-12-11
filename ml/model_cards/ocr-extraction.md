# Model card: document OCR and field extraction (`easyocr` + `rules+gazetteer-v1`)

## What it does
It turns a photo or scan of a medical document (cost estimate, invoice, prescription, discharge summary) or an appeal text into structured fields:
- patient name
- hospital
- amount (BDT)
- diagnosis
- date
- HMACed phone number

Code: `document_ai/ocr.py`, `document_ai/extract.py`, `common/text.py`.

## Components
- **OCR:** EasyOCR (Apache-2.0) with Bangla and English models, pretrained and not fine-tuned. Tesseract is a fallback (`AASTHA_OCR_BACKEND=tesseract`).
- **Rules:** Bangla, Banglish and English patterns for name, amount and date. Bangla digits and lakh/crore are handled. A bill arithmetic check restores comma groupings that OCR lost by picking the reading where items add up to the total. Phone numbers are never taken as amounts.
- **Hospital gazetteer:** 14,146 Bangladeshi facilities with English and Bangla names, from the national facility census (NHFCBD-2025, Kaggle `sanjidh090/nationwide-health-facility-census-bangladesh`), plus a curated list of well-known hospitals and abbreviations (DMCH …). Matching runs in this order:
  1. curated aliases
  2. census names, on whole-word boundaries only
  3. fuzzy match on letterhead lines and "… hospital" spans
- Names made only of facility-type words ("care hospital", "জেনারেল হাসপাতাল") are not used for matching. A fuzzy hit must also agree on the distinctive words, so রহমান ≠ হারুন. An unknown hospital is returned as the cleaned span from the text.
- **NER fallback:** see [ner-banglabert.md](ner-banglabert.md).

## Results
**OCR on rendered documents** (40 documents per cell, `ml/results/ocr/SUMMARY.md`), hospital / amount / name accuracy:

| | EasyOCR | Tesseract |
|---|---|---|
| en clean / scan / photo | 0.975 / 1.0 / 0.8 · 0.95 / 0.925 / 1.0 · 0.95 / 1.0 / 1.0 | 0.975 / 1.0 / 1.0 · 0.95 / 1.0 / 1.0 · 0.925 / 1.0 / 1.0 |
| bn clean / scan / photo | 1.0 / 0.95 / 1.0 · 1.0 / 0.90 / 1.0 · 1.0 / 0.95 / 1.0 | 1.0 / 0.90 / 0.975 · 1.0 / 0.825 / 1.0 · 1.0 / 0.875 / 1.0 |

- Character error rate: EasyOCR en 1–2%, bn 3.5–4.5%.

**Extraction on 1,000 synthetic campaigns** (`ml/results/vm/results/eval_v7/report.md`):
- 1.0 for hospital, amount, name and phone in Bangla, Banglish and English.
- Illness ≥ 0.99.

## Limits
- The test documents were **rendered**, not real phone photos. Stamps, tables, folds, glare and handwriting on real bills will lower accuracy.
- The synthetic appeals follow the generator's templates, so real free-form appeals will be harder. The 1.0 scores are an upper bound.
- Diagnosis uses a keyword list, so rare illnesses and spelling variants are missed.
- EasyOCR took about 6 s per document on the shared VM GPU. The Docker image runs on CPU, so expect it to be slower.
