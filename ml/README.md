# Aastha ML: Evidence Intelligence, Case Linking, Risk Scoring

This is the ML portion of Aastha. The scope comes from deck slides 11–13; see [../docs/project-brief.md](../docs/project-brief.md) §3.

## Components → code location

| Component | Folder | Planned approach |
|---|---|---|
| Document parsing (OCR/HTR, VLM) | `src/aastha_ml/document_ai/` | OCR/HTR for printed and handwritten text, a VLM for layout and fields |
| Bangla/Banglish claim and entity extraction | `src/aastha_ml/nlp/` | Fine-tuned BanglaBERT (NER and claim extraction) |
| Image/document reuse detection | `src/aastha_ml/vision/` | Perceptual hash (pHash/dHash) plus visual embeddings |
| Cross-source case linking | `src/aastha_ml/case_linking/` | Evidence graph, XGBoost/CatBoost pairwise entity matching, graph anomalies |
| Hybrid risk and explanations | `src/aastha_ml/risk/` | Rules, ML signals and graph signals → Low / Review / High, with SHAP reasons |
| Serving | `src/aastha_ml/api/` | FastAPI microservice called by Spring Boot |
| Shared (schemas, HMAC IDs, config) | `src/aastha_ml/common/` | |

## Run the service (for the backend team)

```bash
cd ml
cp .env.example .env               # fill in the secrets
docker compose up -d --build       # full image with PostgreSQL and API key: FastAPI + Bangla/English OCR (CPU)
# or a small text-only image (clients send document text, no OCR):
docker build -t aastha-ml:slim --build-arg OCR=none . && docker run -p 8000:8000 aastha-ml:slim
```

- API docs (OpenAPI): http://localhost:8000/docs · health: `/health` · model versions: `/v1/models`
- Demo UI: http://localhost:8000/demo, only without API keys, so not with compose (synthetic past cases are pre-loaded so linking can be shown)
- Set `AASTHA_HMAC_KEY` to a real secret outside development; payment numbers are stored only as keyed HMACs.
- `/v1/analyze/*` uses the link classifier and the monotone XGBoost scorer that were tested in the paper (version 8), the default since
  28 December 2026. `AASTHA_ENGINE=standard` gives the engine of release 0.2. The format is the same; `/v1/models` shows which engine runs.
  `/v2/triage/monce-tri`, which the Spring Boot gateway calls, is separate and still uses the fixed-weight formula.
  Both evaluated models learned from synthetic campaigns only, and their cut-offs differ for Bangla and Latin appeals.
- Without Docker: `pip install -e ".[ocr,demo,serve]"` then `AASTHA_DEMO=1 uvicorn aastha_ml.api.app:app --port 8000`,
  or the demo alone: `python -m aastha_ml.demo.app` (port 7860).

## Layout

```
ml/
  configs/        experiment and model configs (YAML)
  data/
    raw/          original collected documents and posts (de-identified only, never commit PII)
    external/     public datasets (Bangla NER, OCR and so on)
    synthetic/    controlled mismatch / reuse simulation
    interim/      OCR outputs, extracted fields
    processed/    model-ready tables and splits
  notebooks/      exploration (numbered: 01_xxx.ipynb)
  experiments/kaggle/  Kaggle kernel scripts (heavy training runs on Kaggle, not locally)
  models/         saved checkpoints (gitignored)
  results/        metrics, plots and run outputs pulled back from Kaggle
  scripts/        CLI helpers (data prep, eval)
  src/aastha_ml/  library code
  tests/          unit tests
```

## Rules
- **Privacy:** only de-identified data goes in this tree. Beneficiary IDs are pseudonymous, and payment identifiers are keyed-HMAC.
- **Human in the loop:** model outputs are review signals and never auto-reject a case.
- **Compute:** train on Kaggle (`kaggle-run` skill) and keep the local machine for code and small tests.
- **Numbers:** every metric reported in the report or thesis must trace back to a file in `results/`.
