# Project AASTHA `v0.2.0` Release Notes

**Release Date:** 2026-12-14
**Team:** UIU CSE, Software Engineering Lab — Group 7 (Team Anirban)
**Tagline:** *Verify Before You Donate. Track After You Donate.*

`v0.2.0` delivers a major software engineering, ML verification, API contract, and blockchain milestone ahead of the December 15 progress update. Every ML upgrade has been verified across our 1,000-round + 8-track benchmark suite (`ml/results/sota_1000r/`) while staying strictly within our shared MIG 1g.18gb GPU and CPU-only serving constraints.

---

## What's New in `v0.2.0`

### 1. Core ML Engine `v0.2.0` (`ml/src/aastha_ml/`)
- **`MoNCE-Tri v3` Risk Scorer:** Replaces the hand-set `noisy-or-v0` heuristic with a calibrated, strictly monotonic risk engine (`0 / 100,000` monotonicity violations vs. `20,405 / 100,000` for unconstrained LightGBM).
- **`Mondrian 3-Way HITL` Conformal Triage ($\alpha = 3\%$):** Script-stratified (Bangla vs. Latin) 3-way triage (`auto-clear`, `human-review`, `auto-flag`) ensuring cross-script false-positive parity (`-0.26 pp` gap) while keeping human verifiers in final control (never auto-rejects).
- **`Matcher-XGBoost SNR Gate` + Fast-Path:** Enforces `payment_redirect >= 0.994` edge pruning (eliminating all `5` clean FP edges and `29` noisy edges) and pairs it with `Single_T20` + `MonoLogReg` for a **`471.72x` CPU speedup** (`30.38 ms -> 0.0644 ms` p50).
- **`HMAC Sybil Guard`:** Protects the cross-campaign case graph against fake-benign-link Sybil injection attacks.
- **`CW-ALG v3` + TrOCR RxHand Selective Triage:** Replaces static lexicon snapping with Confidence-Weighted Adaptive Lexicon Gating and 3-way selective deferral. The gain in accuracy first reported is withdrawn (see `docs/CORRECTIONS_2026-12-26.md`).
- **FastAPI `/v2/*` & `pytest` Suite:** Adds `/v2/*` endpoints (with `/v1/*` backward compatibility) backed by an expanded automated `pytest` verification suite.

### 2. Integration Contracts, Blockchain & Live Dashboard
- **OpenAPI 3.1 + JSON Schemas:** Formalized backend/frontend/blockchain contracts in [`integration/api-contracts/openapi-v0.2.0.yaml`](integration/api-contracts/openapi-v0.2.0.yaml) and [`integration/schemas/`](integration/schemas/).
- **Solidity Milestone Escrow (`blockchain/`):** Smart contract module enabling milestone-gated fund disbursement, verifier sign-offs, and transparent donor tracking.
- **Live Interactive Dashboard:** Browser-ready `v0.2.0` interactive demo at [`docs/demo/aastha_v020_live_dashboard.html`](docs/demo/aastha_v020_live_dashboard.html).
- **Reproducible Experiment Pack:** MIG 1g.18gb & Kaggle GPU/VM Pack v2 in [`ml/experiments/gpu_vm_pack_v2/`](ml/experiments/gpu_vm_pack_v2/).

---

## Verified Benchmark Leap (`v0.1.0` -> `v0.2.0`)

> **Correction, 26 December 2026.** The accuracy values first published here came from a benchmark that leaked the answer and from rules tuned on the test words. The table now shows the clean evaluation. Old values, new values and sources: [docs/CORRECTIONS_2026-12-26.md](docs/CORRECTIONS_2026-12-26.md).

| Module & Metric | `v0.1.0` (Dec 11) | `v0.2.0` (Dec 14) |
|---|---|---|
| **Risk Scorer — F1 at the service cut-off `0.30`** | `0.796` | **`0.822`** |
| **Risk Scorer — AUROC / Brier / ECE** | Uncalibrated | **`0.894`** / **`0.128`** / **`0.100`** (last two after recalibration) |
| **Risk Scorer — False alarms at the service cut-off** | `30.7%` | **`11.7%`** |
| **Risk Scorer — Recall at 5% / 1% false alarms** | `43.2%` / `11.7%` | **`38.1%`** / **`11.6%`** |
| **Risk Scorer — Monotonicity Violations** | N/A | **`0 / 100,000`** (vs. `20,405/100k` Uncon. LGBM) |
| **Mondrian HITL ($\alpha = 3\%$) — Recall / Automation** | Static thresholds | Withdrawn, not measured again |
| **Honest appeals flagged, Bangla / Latin (5% cut-off)** | Unmeasured | **`4.7%`** / **`4.0%`** |
| **Matcher SNR Gate (`payment_redirect >= 0.994`)** | No SNR gate | Prunes **all `5` clean FP edges** (**`29`** noisy edges) |
| **Matcher CPU Latency (`Single_T20` + `MonoLogReg`)** | `30.38 ms` p50 | **`0.0644 ms` p50** (**`471.72x`** speedup) |
| **TrOCR reader alone (Exact / CER)** | `53.6%` / `23.7%` | **`53.6%`** / **`23.7%`** (same reader) |
| **CW-ALG v3 word-list rule** | — | Withdrawn, no clean test value |
| **CW-ALG v3 — 3-Way Selective Triage** | — | Withdrawn, no clean test value |

---

## Quick Start & Upgrade Notes

```bash
git clone https://github.com/smalakar-is-here/aastha.git && cd aastha
gh release download v0.2.0 -p "aastha-ml_0.2.0.tar.gz"
docker load -i aastha-ml_0.2.0.tar.gz
docker run -d --name aastha-ml -p 8000:8000 -v "$PWD/ml/models:/models:ro" \
  -e AASTHA_HMAC_KEY=change-me -e AASTHA_DEMO=1 aastha-ml:0.2.0
```

- **Swagger UI (`/v1/*` & `/v2/*`):** `http://localhost:8000/docs`
- **Gradio Demo:** `http://localhost:8000/demo`
- **Standalone Live Dashboard:** open `docs/demo/aastha_v020_live_dashboard.html` in any browser
- **Run Tests:** `cd ml && pytest -q`
- **Backward Compatibility:** All `/v1/*` endpoints remain functional; new integrations should target `/v2/*` per `integration/api-contracts/openapi-v0.2.0.yaml`.
- **Human-in-the-Loop Guarantee:** All model scores and Mondrian triage tiers are advisory review signals for human verifiers and never auto-reject a campaign.

## Documentation Updated in This Release
- [`README.md`](README.md) · [`CHANGELOG.md`](CHANGELOG.md) · [`ml/STATE.md`](ml/STATE.md) · [`docs/WORKLOG.md`](docs/WORKLOG.md)
- Model Cards: [`risk-scorer.md`](ml/model_cards/risk-scorer.md) · [`case-matcher.md`](ml/model_cards/case-matcher.md) · [`trocr-rxhand.md`](ml/model_cards/trocr-rxhand.md)
