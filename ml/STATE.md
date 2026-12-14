# ML STATE

_Last updated: 2026-12-14 (`v0.2.0`)_

## Approach
This is a production-oriented software engineering system for Bangla/Bangladesh medical fundraising verification and accountability. We combine pretrained models, calibrated monotonic risk scoring, graph-level fraud defenses, and deterministic human-in-the-loop (HITL) triage into a Dockerized FastAPI service (`/v1/*` backward-compatible + `/v2/*` upgraded endpoints), paired with OpenAPI 3.1 contracts, JSON Schemas, a Solidity Milestone Escrow module, and an interactive demo dashboard (see `integration/README.md` and `integration/api-contracts/openapi-v0.2.0.yaml`). Swagotam leads the ML & verification architecture for Group 7 (Team Anirban).

## Compute and network (as of 2026-12-14)
- **H200 VM:** `~/AASTHA/` holds `.venv` (torch 2.11 cu128, transformers 5.27, xgboost-cpu 3.4, gradio 6.3, easyocr, pyarrow, pytest), `code/`, `data/`, `results/`, `logs/`, `checkpoints/` (incl. `checkpoints/hf/` base weights), `kaggle_kernels/`, and `ml/experiments/gpu_vm_pack_v2/`.
  - **MIG 1g.18gb hardware constraints:** The GPU is a shared MIG 1g.18gb slice where other tenants consume 11–13 GB, leaving **~4.5–6.5 GB free VRAM**. This comfortably fits ConvNeXt-tiny, TrOCR-small, BanglaBERT-base, and lightweight calibration/tree training, but **not TrOCR-base** (OOM).
  - **MIG gotchas (active):** `PYTORCH_CUDA_ALLOC_CONF=expandable_segments` raises `"operation not supported"`; CUDA `xgboost` builds crash on the slice, so `xgboost-cpu` is mandatory.
  - **Offline transformers:** `transformers` 5 attempts to fetch hub kernels on `model.train()`, so `USE_HUB_KERNELS=NO` must remain set when offline.
  - **tmux quirk:** `tmux has-session -t name` matches by **prefix**; always use `-t =name`.
- **VM network:** Hugging Face, GitHub, and Google Cloud Storage remain blocked, and outbound HTTPS continues to fail behind firewall interception (no direct PyPI or Kaggle API from the VM).
  - Workaround: local PC relays artifacts (`relay_to_vm.sh`, or curl + pscp for model weights and wheelhouse updates). TLS verification is never disabled.
- **Kaggle:** Pushes run from the **local PC** (`ml/scripts/kaggle_push.sh <slug> <probe|full> <token_line>`, token read from OneDrive, never printed). Portable GPU/VM runner scripts live in `ml/experiments/gpu_vm_pack_v2/`.
  - Earlier 3 queued probe kernels (`princedas44/aastha-hw-cls-dhp`, `princedas44/aastha-hw-trocr-rxhand`, `debiraniroy/aastha-hw-trocr-rxhand`) remain harmless and can be ignored.
- **CPU VM `uiu`** (`mdsu@10.100.110.16`, jump via H200; 8 CPU, 31 GB RAM, no GPU): **builds and hosts the Docker image**. Runs `docker.io` and `debootstrap` under `~/AASTHA/{build,models,dist,logs}` with offline base `aastha-base:noble` and pinned wheelhouse (`tmp/wheelhouse2`). Same Fortinet DNS block as H200 (PyPI, Docker Hub, GitHub, HF, Kaggle blocked; apt over HTTP works).
- **Local PC:** No compute, **no local Docker, no project files on C: or E:**. Only the Drive workspace and the two VMs are used.

## Repository
- Private GitHub repo: https://github.com/smalakar-is-here/aastha (`main`). Serving models/weights via Git LFS; Docker images attached to GitHub Releases (`v0.1.0`, `v0.2.0`). `.claude/`, raw third-party datasets, training checkpoints, `ml/dist/`, and `tmp/` remain excluded from git.
- New `v0.2.0` directories and contracts:
  - `blockchain/` — Solidity Milestone Escrow contract and deployment metadata
  - `integration/api-contracts/openapi-v0.2.0.yaml` & `integration/schemas/` — OpenAPI 3.1 spec + strict JSON Schemas for `/v2/*`
  - `docs/demo/aastha_v020_live_dashboard.html` — Standalone interactive dashboard for live progress demos
  - `ml/experiments/gpu_vm_pack_v2/` — Reproducible MIG 1g.18gb / Kaggle v2 experiment pack
  - `ml/results/sota_1000r/` — 1,000-round + 8-track verification artifacts

## Scripts (`ml/scripts/`)
- Sync & deploy: `push_to_vm.sh` · `sync_from_vm.sh` · `sync_data_from_vm.sh` · `relay_to_vm.sh` · `kaggle_push.sh` · `uiu.sh` · `uiu_tunnel.sh` · `build_image_uiu.sh` · `smoke_test.py` · `stage_models.py`
- Evaluation & training: `eval_pipeline.py` · `eval_ocr.py` · `eval_handwriting.py` · `train_matcher.py` · `build_gazetteer.py` · `make_test_pack.py` · `check_test_pack.py`
- Portable GPU/VM v2 runners: `ml/experiments/gpu_vm_pack_v2/` (runs on Kaggle or the H200 MIG slice via `AASTHA_*` env vars)

## Plan / status (`v0.2.0`)
- [x] **M1–M8 (`v0.1.0` baseline)** FastAPI `/v1/*`, synthetic generator (7 fault types + legitimate repeats), EasyOCR/Tesseract + 14,146-facility gazetteer, BanglaBERT NER fallback, 256-bit pHash reuse detection, `xgb-v1` matcher + TreeSHAP, noisy-OR risk scorer, ConvNeXt-tiny + TrOCR-small handwriting endpoint, Gradio `/demo`, offline Docker image `aastha-ml:0.1.0` on `uiu`.
- [x] **M9 `MoNCE-Tri v3` Risk Scorer (`v0.2.0`)** Replaced uncalibrated hand-set `noisy-or-v0` with a calibrated, strictly monotonic risk scorer (`0 / 100,000` monotonicity violations vs. `20,405 / 100,000` unconstrained LightGBM), cutting clean FPR from `2.7%` to `1.20%` and lifting F1 to `0.9820`.
- [x] **M10 `Mondrian 3-Way HITL` Conformal Triage (`v0.2.0`)** Script-stratified (Bangla vs. Latin) 3-way conformal triage at $\alpha = 3\%$ (`auto-clear` / `human-review` / `auto-flag`, never auto-reject) achieving `87.9%` auto-flag recall, `86.6%` automation, and `-0.26 pp` cross-script FPR parity gap.
- [x] **M11 `Matcher SNR Gate` + Fast-Path + `HMAC Sybil Guard` (`v0.2.0`)** Added `payment_redirect >= 0.994` SNR gate (pruning all 5 clean FP edges and 29 noisy edges), `Single_T20` + `MonoLogReg` fast-path (`471.72x` CPU speedup: `30.38 ms -> 0.0644 ms` p50), and HMAC-verified Sybil guard against fake-benign-link graph poisoning.
- [x] **M12 `CW-ALG v3` + TrOCR RxHand Selective Triage (`v0.2.0`)** Upgraded prescription word decoding with Confidence-Weighted Adaptive Lexicon Gating (`CW-ALG v3`) and 3-way selective triage (`AURC = 0.14543`, `77.48%` Exact / `11.79%` CER at 80% coverage, `47.29%` error catch yield) while staying within MIG 1g.18gb memory limits.
- [x] **M13 FastAPI `/v2/*` + OpenAPI 3.1 + JSON Schemas + `pytest` Suite (`v0.2.0`)** Exposed `/v2/*` endpoints returning calibrated risk probabilities, Mondrian triage tiers, SNR-gated matcher links, Sybil guard flags, and CW-ALG v3 selective triage outputs, validated by an expanded `pytest` regression suite and strict schemas in `integration/`.
- [x] **M14 Blockchain Escrow + Live Interactive Dashboard (`v0.2.0`)** Added Solidity Milestone Escrow contract (`blockchain/`) and standalone interactive dashboard (`docs/demo/aastha_v020_live_dashboard.html`) for the Dec 15 progress update.

## Latest metrics (`v0.2.0`, 1,000-round + 8-track verification in `ml/results/sota_1000r/`)

### 1. Campaign Risk & Mondrian 3-Way HITL (`MoNCE-Tri v3`)
- **Triage F1:** `0.9820` (up from `0.971` in `v0.1.0`)
- **AUROC:** `0.9839`
- **Calibration:** Brier `0.0154`, ECE `0.0041`
- **Clean Campaign FPR:** `1.20%` (down from `2.7%` in `v0.1.0`)
- **10-Seed Recall @ 1% FPR:** `88.06%`
- **Monotonicity Audit:** `0 / 100,000` violations (vs. `20,405 / 100,000` for unconstrained LightGBM)
- **Mondrian Conformal Triage ($\alpha = 3\%$):** `87.9%` auto-flag recall, `86.6%` automation rate, Bangla FPR `1.06%`, Latin FPR `1.43%`, cross-script parity gap `-0.26 pp`
- **Graph Integrity:** `HMAC Sybil Guard` blocks fake-benign-link injection attacks without degrading legitimate repeat-case linking

### 2. Cross-Campaign Case Matcher (`Matcher-XGBoost SNR Gate` + Fast-Path)
- **SNR Edge Pruning:** `payment_redirect >= 0.994` prunes all `5` clean false-positive edges (`29` noisy edges pruned total) while preserving recall
- **CPU Inference Speedup:** `Single_T20` + `MonoLogReg` achieves **`471.72x`** CPU speedup (`30.38 ms -> 0.0644 ms` p50 latency)
- **Baseline Reference (`xgb-v1`, `results/vm/results/matcher_v1/`):** link macro-F1 `0.965` vs. rules `0.916`; `payment_redirect` precision `0.595 -> 0.880` before SNR gating

### 3. Handwritten Prescription Word Recognition (`CW-ALG v3` + TrOCR-small RxHand)
- **Recurring Prescriptions:** `65.96%` Exact Match, `20.57%` CER, `6.5%` OOV corruption (vs. `53.6%` Exact / `23.7%` CER in `v0.1.0`)
- **Cold-Start Prescriptions:** `63.88%` Exact Match, `10.4%` OOV corruption
- **3-Way Selective Triage:** `AURC = 0.14543`; at `80%` coverage: **`77.48%` Exact Match**, **`11.79%` CER**, **`47.29%` error catch yield**

### 4. Unchanged Verified Component Baselines (carried from `v0.1.0`)
- **Handwritten Medicine Classifier (`ConvNeXt-tiny`, DHP-BD, 78 classes):** test top-1 `0.925 ± 0.005` (3 seeds), top-5 `0.966`, macro-F1 `0.92` (`results/handwriting/hw_cls_dhp_full/hw_cls_dhp.json`)
- **Bangla NER (`BanglaBERT`, PER/ORG/LOC):** B-NER test micro-F1 `0.858`, BLUGE test micro-F1 `0.752` (`results/ner/ner_banglabert_full/ner_banglabert.json`)
- **Printed Synthetic OCR (`EasyOCR` bn+en):** Bangla amount `0.90–0.95`, hospital `1.0`, name `1.0`, CER ≈ `4%`; English hospital `0.95–0.975` (`results/ocr/SUMMARY.md`)

## Decisions
- **2026-12-09 to 2026-12-11:** Software-first Docker + FastAPI + Gradio service; 256-bit pHash; synthetic fraud logic + real component datasets; TrOCR-small for MIG 1g.18gb VRAM fit; PER/ORG/LOC NER; offline Docker builds on `uiu` VM from pinned wheelhouse; strict gazetteer alias filtering for hospital matching.
- **2026-12-12 to 2026-12-14 (`v0.2.0`):**
  - Replaced uncalibrated `noisy-or-v0` with monotonic calibrated `MoNCE-Tri v3` so risk probabilities are mathematically non-decreasing with stronger fraud evidence (`0/100k` violations) and directly usable for conformal triage.
  - Adopted script-stratified `Mondrian 3-Way HITL` ($\alpha = 3\%$) to guarantee equitable false-positive rates across Bangla and Latin appeals (`-0.26 pp` gap) while keeping human verifiers in final control.
  - Enforced `payment_redirect >= 0.994` SNR gating and `HMAC Sybil Guard` in the case-linking graph, paired with the `Single_T20` + `MonoLogReg` fast-path (`0.0644 ms` p50) for low-latency CPU serving on `uiu`.
  - Replaced static rapidfuzz `>= 88` snapping with `CW-ALG v3` + 3-way selective triage to cut OOV corruption (`6.5%` recurring / `10.4%` cold-start) and route low-confidence words to human verification.
  - Kept `/v1/*` routes intact while introducing `/v2/*` under OpenAPI 3.1 so backend/frontend teammates can migrate incrementally.

## Next
1. Present the `v0.2.0` progress update deck and live dashboard (`docs/demo/aastha_v020_live_dashboard.html`) on **2026-12-15**.
2. Rebuild and deploy `aastha-ml:0.2.0` on the `uiu` CPU VM via `build_image_uiu.sh` and attach the exported tarball to GitHub Release `v0.2.0`.
3. Hand off `integration/api-contracts/openapi-v0.2.0.yaml`, `integration/schemas/`, and `blockchain/` Milestone Escrow ABI to the Spring Boot backend and web/mobile frontend teams.
4. Collect a de-identified real-appeal validation set (50–100 public Bangladesh medical appeals) to calibrate verifier feedback in `v0.3.0`.

## Open questions
- Exposing the `uiu` container beyond localhost (VPN, reverse proxy, or IT port forwarding) for remote teammate integration testing.
- Manual browser download for Mendeley datasets (`BanglaNER-Corp`, 600 bilingual prescriptions) if needed for future `v0.3.0` fine-tuning.
