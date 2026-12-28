# Project AASTHA

[![Release](https://img.shields.io/badge/release-v0.2.0-2563eb.svg)](RELEASE_NOTES_v0.2.0.md)
[![API](https://img.shields.io/badge/OpenAPI-3.1%20(%2Fv2%2F*)-059669.svg)](integration/api-contracts/openapi-v0.2.0.yaml)
[![ML Engine](https://img.shields.io/badge/ML%20Engine-MoNCE--Tri%20v3%20%7C%20CW--ALG%20v3-7c3aed.svg)](ml/STATE.md)
[![Blockchain](https://img.shields.io/badge/Blockchain-Solidity%20Milestone%20Escrow-d97706.svg)](blockchain/)
[![HITL](https://img.shields.io/badge/Triage-Mondrian%203--Way%20HITL%20(Never%20Auto--Reject)-0f766e.svg)](ml/model_cards/risk-scorer.md)

**Aastha: AI-Assisted Fundraising Verification and Blockchain-Based Accountability Platform**
*Verify Before You Donate. Track After You Donate.*
UIU CSE, Software Engineering Lab, Group 7 (Team Anirban)

## Repository Map (`v0.2.0`)

| Path | Status (`v0.2.0`) | Contents |
|---|---|---|
| [ml/](ml/) | Upgraded (`v0.2.0`) | Core ML Engine: `MoNCE-Tri v3` risk scorer, `CW-ALG v3` + TrOCR RxHand, `Matcher-XGBoost` SNR Gate, `HMAC Sybil Guard`, `Mondrian 3-Way HITL`, FastAPI `/v2/*`, Gradio demo, `pytest` suite — see [ml/STATE.md](ml/STATE.md) |
| [ml/model_cards/](ml/model_cards/) | Upgraded (`v0.2.0`) | Verified model cards: [risk-scorer.md](ml/model_cards/risk-scorer.md), [case-matcher.md](ml/model_cards/case-matcher.md), [trocr-rxhand.md](ml/model_cards/trocr-rxhand.md) |
| [ml/results/sota_1000r/](ml/results/sota_1000r/) | New (`v0.2.0`) | 1,000-round + 8-track verification benchmarks, calibration/monotonicity audits, and latency profiles |
| [ml/experiments/gpu_vm_pack_v2/](ml/experiments/gpu_vm_pack_v2/) | New (`v0.2.0`) | Reproducible MIG 1g.18gb & Kaggle GPU/VM training and evaluation pack v2 |
| [integration/](integration/) | Upgraded (`v0.2.0`) | Backend/frontend/blockchain contracts: [OpenAPI 3.1 (`openapi-v0.2.0.yaml`)](integration/api-contracts/openapi-v0.2.0.yaml), [JSON Schemas](integration/schemas/), and [integration/README.md](integration/README.md) |
| [blockchain/](blockchain/) | New (`v0.2.0`) | Solidity Milestone Escrow smart contract, deployment configs, and on-chain disbursement verification artifacts |
| [docs/](docs/) | Updated (`v0.2.0`) | [Project brief](docs/project-brief.md), [engineering worklog](docs/WORKLOG.md), progress update deck, references, and [Live Interactive v0.2.0 Dashboard](docs/demo/aastha_v020_live_dashboard.html) |
| [CHANGELOG.md](CHANGELOG.md) | New (`v0.2.0`) | Full `v0.1.0 -> v0.2.0` engineering changelog and [v0.2.0 Release Notes](RELEASE_NOTES_v0.2.0.md) |

## `v0.1.0 -> v0.2.0` Engineering Highlights

| Component | `v0.1.0` (Dec 11) | `v0.2.0` (Dec 14) |
|---|---|---|
| **Campaign Risk Scorer** | Hand-set `noisy-or-v0`, uncalibrated | **`MoNCE-Tri v3`**: Clean evaluation (10,000 generated campaigns, 10 test blocks): F1 **`0.822`**, AUROC **`0.894`**, false alarms **`11.7%`** at the service cut-off `0.30`; recall **`38.1%`** at 5% false alarms; **`0 / 100,000`** monotonicity violations ([correction](docs/CORRECTIONS_2026-12-26.md)) |
| **Fairness & Conformal Triage** | Static thresholds (`0.3` / `0.6`) | **`Mondrian 3-Way HITL`** ($\alpha = 3\%$). Earlier recall, automation and parity values are withdrawn. At the cut-off for 5% false alarms the scorer flags `4.7%` of honest Bangla and `4.0%` of honest Latin appeals |
| **Case Matcher & Graph Defense** | `xgb-v1` (`30.38 ms` p50; macro-F1 `0.965` came from the superseded benchmark, a newly trained matcher reaches `0.902` in the clean evaluation) | **`Matcher-XGBoost SNR Gate`** (`payment_redirect >= 0.994`, prunes all 5 clean FP edges / 29 noisy edges), **`Single_T20` + `MonoLogReg`** (**`471.72x`** CPU speedup, `0.0644 ms` p50), **`HMAC Sybil Guard`** |
| **Handwritten Rx Reader** | `trocr-small-rxhand-v1` (`53.6%` exact, `23.7%` CER) | **`CW-ALG v3` + TrOCR RxHand**: the word-list rule of the service has no clean test value; the earlier `65.96%`, `63.88%` and `77.48%` are withdrawn. A rule chosen on validation data reaches `59.8%` exact (evaluation only, not in the service) |
| **API, Dashboard & On-Chain** | FastAPI `/v1/*` + Gradio demo | FastAPI `/v2/*` + [OpenAPI 3.1](integration/api-contracts/openapi-v0.2.0.yaml) + [JSON Schemas](integration/schemas/) + [Solidity Milestone Escrow](blockchain/) + [Live Dashboard](docs/demo/aastha_v020_live_dashboard.html) |

## Quick Start: Run the ML Service (Teammates)

**Connecting the website? Follow [integration/ML_INTEGRATION_GUIDE.md](integration/ML_INTEGRATION_GUIDE.md)** (Java client, TypeScript types, real examples).

```bash
docker run -d --name aastha-ml -p 8000:8000 -e AASTHA_HMAC_KEY=choose-a-long-secret -e AASTHA_DEMO=1 ghcr.io/smalakar-is-here/aastha-ml:0.4.0
```

The models for Bangla names and handwriting are extra files in Git LFS (about 800 MB): clone with `git lfs install` done and add `-v "$PWD/ml/models:/models:ro"`.

- Wait 1 to 3 minutes, then open **http://localhost:8000/docs** (FastAPI `/v1/*` & `/v2/*` Swagger UI) and **http://localhost:8000/demo** (Gradio demo UI).
- Open [docs/demo/aastha_v020_live_dashboard.html](docs/demo/aastha_v020_live_dashboard.html) directly in any browser for the standalone interactive `v0.2.0` verification & escrow dashboard.
- Run the automated test suite locally or on the VM: `cd ml && pytest -q`.
- Test files with expected results: the demo's **Test files** tab, or [ml/src/aastha_ml/demo/samples/](ml/src/aastha_ml/demo/samples/README.md).
- Older `/v2` contracts (not for the website, see the guide): [integration/README.md](integration/README.md), [integration/api-contracts/openapi-v0.2.0.yaml](integration/api-contracts/openapi-v0.2.0.yaml), and [integration/schemas/](integration/schemas/).
- With PostgreSQL and API key: `cd ml && cp .env.example .env`, fill in the secrets, `docker compose pull && docker compose up -d`; add `--build` to build the image yourself (requires internet for pip; use `Dockerfile.offline` for air-gapped/firewalled hosts).
- **Human-in-the-Loop Policy:** Model outputs and Mondrian 3-Way HITL triage labels are review signals for human verifiers; they never auto-reject a campaign on their own.
