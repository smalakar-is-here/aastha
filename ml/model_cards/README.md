# AASTHA ML model cards

One card per model in the AASTHA ML service (version 0.5.0). Each card says what the model does, what it was trained and tested on, how well it did, and where it fails. Every number links to the results file it came from.

**Read this first.** All outputs are review signals for human verifiers. No model output may reject a campaign or block a payout on its own.

| Card | Model | Version string | Used by |
|---|---|---|---|
| [ocr-extraction.md](ocr-extraction.md) | EasyOCR (bn+en) + rules + national hospital gazetteer | `easyocr`, `rules+gazetteer-v1` | `/v1/documents/extract`, `/v1/analyze/*` |
| [ner-banglabert.md](ner-banglabert.md) | BanglaBERT token classifier (PER/ORG/LOC) | `banglabert-ner-v1` | fallback for names and hospitals in extraction |
| [medicine-classifier.md](medicine-classifier.md) | ConvNeXt-tiny, 78 handwritten medicine names | `convnext-medcls-v1` | `/v1/documents/handwriting` |
| [trocr-rxhand.md](trocr-rxhand.md) | TrOCR-small, handwritten prescription words | `trocr-small-rxhand-v1` | `/v1/documents/handwriting` |
| [case-matcher.md](case-matcher.md) | XGBoost classifier for pairs of campaigns | `xgb_links_paper_v8` | case linking across campaigns |
| [risk-scorer.md](risk-scorer.md) | XGBoost with monotone constraints, beside fixed rules | `xgb_monotone_paper_v8` | the final risk level |

`GET /v1/models` on the running service returns the live version strings.

## Shared caveats
- **Real versus synthetic.** The handwriting and NER models were tested on real public datasets. The fraud logic (matcher, risk scorer, end-to-end triage) was tested on **synthetic** campaigns, because no public Bangladeshi fundraising-fraud dataset exists. The synthetic numbers show the logic works as designed. They do not show how often real fraud is caught. A de-identified real-appeal test set is the next step.
- **Compute.** Training and evaluation ran on university servers and Kaggle. The service runs on CPU.
- **Privacy.** Phone and payment numbers are replaced by keyed HMACs before storage (`phone_hmac`). The repository holds no personal data.
