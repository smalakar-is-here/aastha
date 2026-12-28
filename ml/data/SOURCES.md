# Real data sources (searched 2026-12-09)

**Bottom line:** no public dataset of *Bangladeshi fundraising appeals labelled for fraud* exists. So:
- the fraud and consistency logic is trained and evaluated on our **synthetic generator**;
- **real public datasets** cover the individual components (Bangla NER, handwritten prescriptions, receipt extraction);
- a small **hand-collected real set** (public Facebook appeals plus known scam cases) is used as a final reality check.

Check each dataset's license on its page before use. Most Mendeley Data sets are CC BY 4.0.

## A. Component datasets (download → `ml/data/external/`)

| Use in Aastha | Dataset | Size | Link |
|---|---|---|---|
| Bangla NER (names, places) for claim extraction / BanglaBERT fine-tune | **BanglaNER-Corp** (PER/ORG/LOC/MISC, CoNLL format) | 6,162 sentences | [Mendeley](https://data.mendeley.com/datasets/dy4nhv5tj2/2) |
| Bangla NER, large | **BanNERD** (human-annotated) | 85k+ sentences | [arXiv 2502.11198](https://arxiv.org/abs/2502.11198) / [NAACL Findings 2025](https://aclanthology.org/2025.findings-naacl.380) |
| Bangla NER baselines | BanglaCoNER shared task; person-only model `saiful9379/BanglaNER` | n/a | [arXiv 2303.09306](https://arxiv.org/abs/2303.09306v2), [HF model](https://huggingface.co/saiful9379/BanglaNER) |
| Prescription OCR (Bangla + English, full pages) | **Image-to-Text Bilingual Dataset from Medical Prescriptions** (Gazipur hospitals, de-identified) | ~600 images | [Mendeley](https://data.mendeley.com/datasets/tg2hm7n2bs/1) |
| Handwritten medicine-name recognition | **Doctor's Handwritten Prescription BD** | 4,680 word images, 78 classes | [Mendeley](https://data.mendeley.com/datasets/zjjtptvn6f) |
| Handwritten prescription words | **RxHandBD** | 5,578 images, 1,559 words | [Mendeley](https://data.mendeley.com/datasets/dsb5r6vskg/3), [Zenodo](https://zenodo.org/records/18478741) |
| Bill/receipt key-field extraction (total, date, company) | **SROIE** (1,000 receipts), **CORD** (1,000 receipts, ~30 fields) | n/a | [SROIE (Voxel51)](https://docs.voxel51.com/dataset_zoo/datasets_hf/scanned_receipts.html), [CORD/CORE paper](https://arxiv.org/html/2406.04493v1) |

## B. Fraud / fundraising references (not BD, for design and validation ideas)
- **"I call BS: Fraud Detection in Crowdfunding Campaigns"**: 700 campaigns annotated fraud / not fraud (GoFundMe and others), plus 192 confirmed GoFraudMe cases. The authors say the data is available to researchers on request. [arXiv 2006.16849](https://arxiv.org/pdf/2006.16849)
- Large GoFundMe medical-campaign studies (text only, no fraud labels): [PMC8887155](https://pmc.ncbi.nlm.nih.gov/articles/PMC8887155), [JMIR 2025](https://www.jmir.org/2025/1/e72475), [JMIR 2023 cancer campaigns](https://www.jmir.org/2023/1/e44197)

## C. Real Bangladeshi cases (manual collection → `ml/data/raw/real_cases/`)
- Fact-check of a fundraiser scam (an Indian child's photo reused for a fake BD appeal, which is exactly our `doc_reuse` pattern): [Newschecker BD](https://bangladesh.newschecker.co/en/viral/fundraiser-scam-naeem)
- Context: BD medical crowdfunding is unorganised and fraud does occur: [TBS News](https://www.tbsnews.net/node/590294)
- Adjacent labelled BD misinformation corpora (fact-checked Facebook posts): [Mendeley ckkpwwydw8](https://data.mendeley.com/datasets/ckkpwwydw8/3), [BanglaFakeNews2025](https://data.mendeley.com/datasets/c6hf7g5f3t)
- **Plan:** collect 50–100 public appeals from Facebook groups and pages and from fact-checker scam reports (Newschecker, FactWatch, Rumor Scanner). Store them de-identified (names → pseudonyms, numbers → HMAC), label them by hand, and use them as the real-world test set.

## Downloaded (2026-12-09): on the VM at `~/AASTHA/data/external/`, mirrored to `ml/data/external/`

| Folder | Content | Size | Source / license | Used for |
|---|---|---|---|---|
| `bd_facility_directory` | **NHFCBD-2025**: 38,886 BD health facilities, English + Bangla names, type, district | 8.9M | Kaggle `sanjidh090/nationwide-health-facility-census-bangladesh` | **Hospital gazetteer, now live** (14,146 hospitals, diagnostic centres and similar → `document_ai/data/hospitals_bd.json`) |
| `bd_healthcare_directory` | Catalogue of 2,027 BD health datasets with license class | 1.9M | Kaggle `rajandasguptaml/bangladesh-healthcare-dataset-directory` | Finding more data |
| `b_ner` | B-NER Bangla NER corpus | 117M | Kaggle `mdzahidulhaquealvi/b-ner` | BanglaBERT NER fine-tune |
| `bangla_ner_towhid` | Bangla NER (token/tag text) | 20M | Kaggle `towhidahmedfoysal/bangla-name-entity-recognition` | NER fine-tune |
| `bluge_ner` | BLUGE Bengali NER (train/val/test parquet) | 848K | Kaggle `nahidhub/bluge-bengali-named-entity-recognition-ner` | NER fine-tune and evaluation |
| `bengali_medical` | Bengali medical NER, specialist classification, gazetteers | 300K | Kaggle `saurabhshahane/bengali-medical-dataset` | Diagnosis/illness vocabulary |
| `doctors_handwritten_prescription_bd` | 4,680 handwritten medicine-name images, 78 classes | 31M | Kaggle `mamun1113/doctors-handwritten-prescription-bd-dataset` (mirror of the Mendeley set) | Prescription HTR |
| `rxhandbd` | RxHandBD handwritten prescription words, train/test | 73M | [Zenodo 18478741](https://zenodo.org/records/18478741), MIT | Prescription HTR |
| `bd_medicines` | Medicines sold in Bangladesh, 13,934 brand names used (`medicine.csv.gz`; added 2026-12-26, on `uiu` at `~/AASTHA/clean_eval_v7/data/`) | 0.6M | Kaggle `ahmedshahriarsakib/assorted-medicine-dataset-of-bangladesh`, CC0 | Word list of the correction rule for handwritten words (paper version 7) |

**Small files of other public projects, used only to compare results (2026-12-27, in `ml/experiments/sota_v8/`):** `label_fixes_shams.csv` (label corrections of
[bangla-prescription-analyzer](https://github.com/Shams-Sajid-Rahman/bangla-prescription-analyzer)), `others/label_fixes_medilens.csv` (from a notebook of
[MediLens](https://github.com/rogerwardrin/MediLens/tree/data-upload)), `others/gemini_rxsafe.csv` and `others/claude30_rxsafe.csv` (readings published by
[rxsafe](https://github.com/theniyazkhan/rxsafe)). Check the license of each project before publishing these files. None of them was used for training.

**Still needed: Mendeley files block every automated download (a bot check).** Please download these in a browser and put the files in `ml/data/external/_manual/`, and I'll move them to the VM:
1. BanglaNER-Corp → `BanglaNER-Corp.json`: https://data.mendeley.com/datasets/dy4nhv5tj2/2
2. Image-to-Text Bilingual Prescriptions (600 full-page prescriptions) → `Prescription_Dataset(600)…zip`: https://data.mendeley.com/datasets/tg2hm7n2bs/1

## Access notes
- **The VM can reach:** PyPI, the PyTorch index, the Kaggle API (metadata only), Zenodo, and the Mendeley API (metadata only).
- **Blocked from the VM:** Hugging Face, GitHub, and Google Cloud Storage. Kaggle file downloads come from Google Cloud Storage, so they are blocked too.
- **Workaround:** `ml/scripts/relay_to_vm.sh` uses the local PC only to move bytes (download, copy to the VM, delete the local copy). Use it for Kaggle datasets and any direct URL (Hugging Face models included).
- **Mendeley:** file downloads are blocked everywhere except a real browser.
