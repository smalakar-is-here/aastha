# ML Deliverables for the Team

> **Start here: [ML_INTEGRATION_GUIDE.md](ML_INTEGRATION_GUIDE.md).** It is written for ML service 0.6.0.

**Decision (2026-12-09):** the ML runs as a **separate service**. The website and the mobile app never load model files directly.

```
Website (Next.js) ─┐
                   ├─► Spring Boot backend ──HTTP/JSON──► Aastha ML Service (FastAPI, Docker)
Mobile app ────────┘                                       ├─ OCR + field extraction
                                                           ├─ Names and hospitals in Bangla text
                                                           ├─ Image/document reuse (perceptual hash)
                                                           ├─ Case linking (XGBoost matcher + graph)
                                                           └─ Risk level + reasons
```

**Why not put models in the app:**
- The language and OCR models are hundreds of MB and need a GPU or a strong CPU, which is too heavy for phones and browsers.
- Duplicate and case-linking checks must compare against *all* past cases, and that history lives on the server.
- Patient documents should not be processed on random client devices (privacy).
- Updating a model then means redeploying one service instead of releasing a new app.

## What is here

| File | For whom | What |
|---|---|---|
| [ML_INTEGRATION_GUIDE.md](ML_INTEGRATION_GUIDE.md) | Backend, frontend | Start the service, connect it, rules, meaning of every signal |
| [Java module](../backend/src/main/java/com/aastha/backend/ml/) | Backend | Queue, storage, access rules and endpoints. Copy it into the Spring Boot project and write `CampaignEvidence` |
| [Panel](../frontend/src/components/verifier/MlAnalysisPanel.tsx), [requests](../frontend/src/lib/mlApi.ts), [types](../frontend/src/types/mlAnalysis.ts) | Frontend | The automatic check on the verifier page |
| [examples/](examples/) | Both | Real requests and answers |
| [api-contracts/openapi-live.json](api-contracts/openapi-live.json) | Both | Exact description of all endpoints, written by the running service |
| [tests/check_ml_service.py](tests/check_ml_service.py) | Whoever runs the service | Checks a running service |
| [tests/check_panel.py](tests/check_panel.py) | Frontend | Checks the panel in a browser |
| [tests/load_test.py](tests/load_test.py) | Whoever runs the service | Measures how much it can handle |
| [Model cards](../ml/model_cards/) | Report | What each model does, results, limits |

**Outdated, do not use:** `api-contracts/openapi-v0.2.0.yaml`, the Postman collection and `schemas/`. They describe `/v2` requests that the service does not understand.
