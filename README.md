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
| **Campaign Risk Scorer** | Hand-set `noisy-or-v0` (F1 `0.971`, Clean FPR `2.7%`, uncalibrated) | **`MoNCE-Tri v3`**: F1 **`0.9820`**, AUROC **`0.9839`**, Brier **`0.0154`**, ECE **`0.0041`**, Clean FPR **`1.20%`**, 10-seed R@1%FPR **`88.06%`**, **`0 / 100,000`** monotonicity violations |
| **Fairness & Conformal Triage** | Static thresholds (`0.3` / `0.6`) | **`Mondrian 3-Way HITL`** ($\alpha = 3\%$): **`87.9%`** auto-flag recall, **`86.6%`** automation, Bangla FPR **`1.06%`** vs. Latin FPR **`1.43%`** (parity gap **`-0.26 pp`**) |
| **Case Matcher & Graph Defense** | `xgb-v1` (macro-F1 `0.965`, `30.38 ms` p50) | **`Matcher-XGBoost SNR Gate`** (`payment_redirect >= 0.994`, prunes all 5 clean FP edges / 29 noisy edges), **`Single_T20` + `MonoLogReg`** (**`471.72x`** CPU speedup, `0.0644 ms` p50), **`HMAC Sybil Guard`** |
| **Handwritten Rx Reader** | `trocr-small-rxhand-v1` (`53.6%` exact, `23.7%` CER) | **`CW-ALG v3` + TrOCR RxHand**: Recurring **`65.96%`** Exact / **`20.57%`** CER / **`6.5%`** OOV corrupt; Cold-Start **`63.88%`** Exact / **`10.4%`** OOV corrupt; 3-Way Selective Triage `AURC = 0.14543` (**`77.48%`** Exact / **`11.79%`** CER at 80% coverage, **`47.29%`** error catch yield) |
| **API, Dashboard & On-Chain** | FastAPI `/v1/*` + Gradio demo | FastAPI `/v2/*` + [OpenAPI 3.1](integration/api-contracts/openapi-v0.2.0.yaml) + [JSON Schemas](integration/schemas/) + [Solidity Milestone Escrow](blockchain/) + [Live Dashboard](docs/demo/aastha_v020_live_dashboard.html) |

## Quick Start: Run the ML Service (Teammates)

You need **Docker** and **Git LFS** (`git lfs install` once). Serving weights (~800 MB) are tracked via Git LFS.

```bash
git clone https://github.com/smalakar-is-here/aastha.git && cd aastha
# 1) Pull the prebuilt image from GitHub Releases (v0.2.0, or v0.1.0 for legacy /v1-only setups)
gh release download v0.2.0 -p "aastha-ml_0.2.0.tar.gz"      # or download from the Releases page
docker load -i aastha-ml_0.2.0.tar.gz
# 2) Run the container with models mounted read-only
docker run -d --name aastha-ml -p 8000:8000 -v "$PWD/ml/models:/models:ro" \
  -e AASTHA_HMAC_KEY=change-me -e AASTHA_DEMO=1 aastha-ml:0.2.0
```

- Wait about a minute, then open **http://localhost:8000/docs** (FastAPI `/v1/*` & `/v2/*` Swagger UI) and **http://localhost:8000/demo** (Gradio demo UI).
- Open [docs/demo/aastha_v020_live_dashboard.html](docs/demo/aastha_v020_live_dashboard.html) directly in any browser for the standalone interactive `v0.2.0` verification & escrow dashboard.
- Run the automated test suite locally or on the VM: `cd ml && pytest -q`.
- Test files with expected results: the demo's **Test files** tab, or [ml/src/aastha_ml/demo/samples/](ml/src/aastha_ml/demo/samples/README.md).
- Backend & blockchain integration contracts: [integration/README.md](integration/README.md), [integration/api-contracts/openapi-v0.2.0.yaml](integration/api-contracts/openapi-v0.2.0.yaml), and [integration/schemas/](integration/schemas/).
- To build the image yourself instead: `cd ml && docker compose up --build` (requires internet for pip; use `Dockerfile.offline` for air-gapped/firewalled hosts).
- **Human-in-the-Loop Policy:** Model outputs and Mondrian 3-Way HITL triage labels are review signals for human verifiers; they never auto-reject a campaign on their own.
