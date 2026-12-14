# Changelog

All notable changes to **Project AASTHA** (UIU CSE Software Engineering Lab, Group 7 / Team Anirban) are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-14

### Added
- **Core ML Engine `v0.2.0` (`ml/src/aastha_ml/`):**
  - **`MoNCE-Tri v3` Risk Scorer:** Calibrated, strictly monotonic campaign risk scorer replacing hand-set `noisy-or-v0`.
  - **`Mondrian 3-Way HITL` Conformal Triage ($\alpha = 3\%$):** Script-stratified (Bangla vs. Latin) 3-way human-in-the-loop triage (`auto-clear`, `human-review`, `auto-flag`; never auto-rejects).
  - **`Matcher-XGBoost SNR Gate` & Fast-Path:** `payment_redirect >= 0.994` edge-pruning gate plus `Single_T20` + `MonoLogReg` CPU fast-path.
  - **`HMAC Sybil Guard`:** Cryptographic defense against fake-benign-link injection attacks in the cross-campaign graph.
  - **`CW-ALG v3` + TrOCR RxHand Selective Triage:** Confidence-Weighted Adaptive Lexicon Gating with 3-way selective triage for handwritten prescription words.
  - **FastAPI `/v2/*` Endpoints & Expanded `pytest` Suite:** Versioned `/v2/*` API routes alongside backward-compatible `/v1/*` endpoints, backed by automated regression and invariant tests.
- **Integration Contracts (`integration/`):**
  - OpenAPI 3.1 specification at `integration/api-contracts/openapi-v0.2.0.yaml`.
  - Strict JSON Schemas under `integration/schemas/` for backend (Spring Boot), frontend, and blockchain consumers.
- **Blockchain Accountability (`blockchain/`):**
  - Solidity **Milestone Escrow** smart contract supporting milestone-gated fund disbursement and verifiable audit trails.
- **Live Interactive Demo (`docs/demo/`):**
  - Standalone browser-ready dashboard at `docs/demo/aastha_v020_live_dashboard.html`.
- **Verification & Reproducible Experiments:**
  - 1,000-round + 8-track verification artifacts under `ml/results/sota_1000r/`.
  - Portable MIG 1g.18gb & Kaggle GPU/VM training/eval pack under `ml/experiments/gpu_vm_pack_v2/`.
- **Release Documentation:**
  - Added `CHANGELOG.md` and `RELEASE_NOTES_v0.2.0.md`; updated `README.md`, `ml/STATE.md`, `docs/WORKLOG.md`, and all three upgraded model cards (`risk-scorer.md`, `case-matcher.md`, `trocr-rxhand.md`).

### Changed
- **Risk Scoring & Calibration (`MoNCE-Tri v3` vs. `noisy-or-v0`):**
  - Triage F1 improved from `0.971` to **`0.9820`**; Clean FPR cut from `2.7%` to **`1.20%`**.
  - Achieved AUROC **`0.9839`**, Brier **`0.0154`**, ECE **`0.0041`**, 10-seed R@1%FPR **`88.06%`**, and **`0 / 100,000`** monotonicity violations (vs. `20,405 / 100,000` for unconstrained LightGBM).
- **Cross-Script Fairness (`Mondrian 3-Way HITL`, $\alpha = 3\%$):**
  - Achieved **`87.9%`** auto-flag recall and **`86.6%`** automation with Bangla FPR **`1.06%`** vs. Latin FPR **`1.43%`** (parity gap **`-0.26 pp`**).
- **Case Matcher Precision & Latency:**
  - `payment_redirect >= 0.994` SNR gate prunes all **`5`** clean FP edges (**`29`** noisy edges pruned total).
  - `Single_T20` + `MonoLogReg` delivers **`471.72x`** CPU speedup (`30.38 ms -> 0.0644 ms` p50).
- **Handwritten Prescription Decoding (`CW-ALG v3` vs. static rapidfuzz `>= 88`):**
  - Recurring Exact Match improved from `53.6%` to **`65.96%`** (CER `23.7% -> 20.57%`, OOV corrupt **`6.5%`**); Cold-Start reaches **`63.88%`** Exact / **`10.4%`** OOV corrupt.
  - 3-Way Selective Triage achieves **`AURC = 0.14543`** (**`77.48%`** Exact / **`11.79%`** CER at `80%` coverage, **`47.29%`** error catch yield).

---

## [0.1.0] - 2026-12-11

### Added
- Initial Dockerized FastAPI `/v1/*` ML service (`aastha-ml:0.1.0`, offline build on `uiu` CPU VM) and Gradio `/demo` UI with built-in test pack (`demo/samples/`).
- Document extraction pipeline: EasyOCR (bn+en) + Tesseract fallback, 14,146-facility national hospital gazetteer, and BanglaBERT NER (`PER`/`ORG`/`LOC`, B-NER micro-F1 `0.858`, BLUGE `0.752`).
- Reuse detection (256-bit pHash), `xgb-v1` case matcher (macro-F1 `0.965`, TreeSHAP reasons), and hand-set `noisy-or-v0` risk scorer (F1 `0.971`, clean FPR `2.7%`).
- Handwriting endpoint (`POST /v1/documents/handwriting`): ConvNeXt-tiny medicine classifier (top-1 `0.925 ± 0.005`) and TrOCR-small word reader (exact `0.536`, CER `0.237`).
- Initial model cards, `ml/STATE.md`, `docs/WORKLOG.md`, and `integration/README.md`.
