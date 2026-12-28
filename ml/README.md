# Aastha ML: Evidence Intelligence, Case Linking, Risk Scoring

The ML service of AASTHA, version 0.6.0. Status and decisions: [STATE.md](STATE.md). Connecting the website: [the guide](../integration/ML_INTEGRATION_GUIDE.md).

| Part | Folder | What runs in the service |
|---|---|---|
| Reading documents | `src/aastha_ml/document_ai/` | EasyOCR for printed Bangla and English, PDF pages, rules and a list of 14,146 health facilities. Handwriting: TrOCR-small and ConvNeXt-tiny (extra files) |
| Reading the appeal | `src/aastha_ml/nlp/` | Rules; BanglaBERT for names, hospitals and places (extra file) |
| Reused pictures and documents | `src/aastha_ml/vision/` | Perceptual hash, 256 bits |
| Links between campaigns | `src/aastha_ml/case_linking/` | XGBoost classifier; campaigns saved in PostgreSQL or SQLite |
| Risk level and reasons | `src/aastha_ml/risk/` | XGBoost with monotone constraints (stronger evidence never lowers the score), beside fixed rules |
| Web service | `src/aastha_ml/api/` | FastAPI with API keys, limits, background jobs, audit log and metrics |
| Quality on real campaigns | `src/aastha_ml/quality.py`, `pilot/`, `monitoring/` | Decisions of the verifiers, alarms, [test on real appeals](pilot/README.md) |

## Run the service (for the backend team)

```bash
cd ml
cp .env.example .env               # fill in the secrets
docker compose pull                # the published image; or build it yourself: docker compose build
docker compose up -d               # service with Bangla/English OCR (CPU), PostgreSQL, API key and daily backup
# or a small text-only image (clients send document text, no OCR):
docker build -t aastha-ml:slim --build-arg OCR=none . && docker run -p 8000:8000 aastha-ml:slim
```

- API docs (OpenAPI): http://localhost:8000/docs · health: `/health` · model versions: `/v1/models`
- Demo UI: http://localhost:8000/demo, only without API keys, so not with compose (synthetic past cases are pre-loaded so linking can be shown)
- Set `AASTHA_HMAC_KEY` to a real secret outside development; payment numbers are stored only as keyed HMACs.
- `/v1/analyze/*` uses the link classifier and the monotone XGBoost scorer that were tested in the paper (version 8), the default since
  28 December 2026. `AASTHA_ENGINE=standard` gives the engine of release 0.2. The format is the same; `/v1/models` shows which engine runs.
  `/v2/*` is separate, still uses the fixed-weight formula of 0.2, and is not for the website.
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
  pilot/          test on real appeals with two reviewers
  monitoring/     alarms for Prometheus
  models/         models of the service that are too large for the image (Git LFS)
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
