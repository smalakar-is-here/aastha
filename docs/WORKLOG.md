# Work Log

Newest first. One entry per task: what was done, where it ran, and the outputs, with links to files in this workspace.

---

## 2026-12-12 to 2026-12-14: `v0.2.0` Release Sprint — Core ML Engine v0.2.0, 1,000-Round SOTA Verification, Blockchain Escrow, API Contracts, Live Dashboard & Progress Update
- **Where:** Core ML code, verification scripts, schemas, smart contracts, dashboard, and documentation built in the workspace and verified on the H200 MIG 1g.18gb VM (`~/AASTHA/`) and Kaggle GPU/VM Pack v2; prepared for `v0.2.0` GitHub release ahead of the 2026-12-15 UIU CSE Software Engineering Lab progress update.
- **Done:**
  - **1,000-Round + 8-Track SOTA Verification (`ml/results/sota_1000r/`):** Executed a 1,000-round multi-seed and 8-track stress-test suite covering risk calibration, monotonicity auditing (`100,000` perturbation checks), cross-script Mondrian fairness, SNR graph pruning, CPU latency profiling, Sybil link-injection robustness, and prescription OOV/selective-triage evaluation.
  - **GPU/VM Pack v2 (`ml/experiments/gpu_vm_pack_v2/`):** Consolidated reproducible training and evaluation scripts engineered for the shared MIG 1g.18gb VRAM envelope (~4.5–6.5 GB free, `xgboost-cpu`, `USE_HUB_KERNELS=NO`) and portable Kaggle runs.
  - **Core ML Engine `v0.2.0` (`ml/src/aastha_ml/`):**
    - **`MoNCE-Tri v3` Risk Scorer:** Upgraded from hand-set `noisy-or-v0` to a calibrated monotonic scorer achieving F1 `0.9820`, AUROC `0.9839`, Brier `0.0154`, ECE `0.0041`, Clean FPR `1.20%`, 10-seed R@1%FPR `88.06%`, and `0 / 100,000` monotonicity violations (vs. `20,405 / 100,000` for unconstrained LightGBM).
    - **`Mondrian 3-Way HITL` Conformal Triage ($\alpha = 3\%$):** Added Bangla/Latin script-stratified conformal prediction (`87.9%` auto-flag recall, `86.6%` automation, Bangla FPR `1.06%`, Latin FPR `1.43%`, parity gap `-0.26 pp`; strictly review-only, never auto-rejects).
    - **`Matcher-XGBoost SNR Gate` + Fast-Path + `HMAC Sybil Guard`:** Added `payment_redirect >= 0.994` edge pruning (eliminating all `5` clean FP edges and `29` noisy edges), deployed `Single_T20` + `MonoLogReg` fast-path (`471.72x` CPU speedup, `30.38 ms -> 0.0644 ms` p50), and added HMAC-backed defense against fake-benign-link Sybil poisoning.
    - **`CW-ALG v3` + TrOCR RxHand Selective Triage:** Upgraded prescription word post-processing to Confidence-Weighted Adaptive Lexicon Gating (`65.96%` Exact / `20.57%` CER / `6.5%` OOV corrupt on recurring; `63.88%` Exact / `10.4%` OOV corrupt on cold-start) with 3-way selective triage (`AURC = 0.14543`, `77.48%` Exact / `11.79%` CER at `80%` coverage, `47.29%` error catch yield).
    - **FastAPI `/v2/*` & `pytest` Suite:** Added `/v2/*` endpoints alongside backward-compatible `/v1/*` routes and expanded the automated `pytest` suite to verify monotonicity, conformal intervals, SNR pruning, Sybil defense, and schema compliance.
  - **OpenAPI 3.1 + JSON Schemas (`integration/`):** Authored `integration/api-contracts/openapi-v0.2.0.yaml` and strict JSON Schemas under `integration/schemas/` for backend (Spring Boot), frontend, and blockchain integration.
  - **Solidity Milestone Escrow Contract (`blockchain/`):** Implemented the Milestone Escrow smart contract supporting verified milestone-gated fund releases, verifier sign-offs, and transparent donor audit trails.
  - **Live Interactive Dashboard (`docs/demo/aastha_v020_live_dashboard.html`):** Built a standalone, browser-ready interactive dashboard showcasing `v0.2.0` campaign verification, Mondrian 3-Way HITL triage, matcher SNR graph inspection, CW-ALG v3 prescription triage, and milestone escrow tracking.
  - **Progress Update Deck & Release Documentation:** Prepared the 2026-12-15 progress update presentation deck and updated `README.md`, `ml/STATE.md`, `docs/WORKLOG.md`, all three upgraded model cards (`risk-scorer.md`, `case-matcher.md`, `trocr-rxhand.md`), `CHANGELOG.md`, and `RELEASE_NOTES_v0.2.0.md`.
- **Outputs:** [../README.md](../README.md), [../CHANGELOG.md](../CHANGELOG.md), [../RELEASE_NOTES_v0.2.0.md](../RELEASE_NOTES_v0.2.0.md), [../ml/STATE.md](../ml/STATE.md), [../ml/model_cards/](../ml/model_cards/), [../ml/results/sota_1000r/](../ml/results/sota_1000r/), [../ml/experiments/gpu_vm_pack_v2/](../ml/experiments/gpu_vm_pack_v2/), [../integration/api-contracts/openapi-v0.2.0.yaml](../integration/api-contracts/openapi-v0.2.0.yaml), [../integration/schemas/](../integration/schemas/), [../blockchain/](../blockchain/), [demo/aastha_v020_live_dashboard.html](demo/aastha_v020_live_dashboard.html)

## 2026-12-11: Pushed to GitHub (private)
- **Where:** local git in the workspace → GitHub. **Done:** private repo https://github.com/smalakar-is-here/aastha (branch `main`). Code, docs, results and model cards in git; serving models, EasyOCR weights and the slide deck in Git LFS (~1.2 GB); Docker image attached to release `v0.1.0`. Excluded: `.claude/` (skill pack), downloaded datasets (third-party licences), training checkpoints, regenerable eval datasets, `ml/dist/`, `tmp/`. Secret scan found no passwords/keys/tokens. Root README has a teammate quick start.

## 2026-12-11: Test pack, demo test-files tab, telemetry off
- **Where:** pack generated and checked on the H200; image rebuilt and redeployed on uiu.
- **Done:** `ml/scripts/make_test_pack.py` builds 6 rendered bills (en/bn × clean/scan/photo), 8 real medicine-name crops and 6 real prescription words (test sets, unseen in training), and 3 appeal+bill scenarios, each with expected values. `check_test_pack.py` ran them through the service code: bills hospital 6/6, amount 6/6; medicine top-1 7/8, top-5 8/8; words exact 5/6; scenarios consistent→Low, inflated amount→High (AMOUNT_EXCEEDS_EVIDENCE), wrong hospital→High (HOSPITAL_MISMATCH). Pack ships in the image (`demo/samples/`) as clickable examples and a "Test files" zip tab; copy on uiu at `~/AASTHA/test_files` (Desktop shortcut). Gradio analytics/HF telemetry disabled (privacy; the call hung behind the firewall). Empty inputs now show a hint instead of red errors.
- **Outputs:** [../ml/src/aastha_ml/demo/samples/README.md](../ml/src/aastha_ml/demo/samples/README.md), [../ml/results/vm/results/test_pack/check.json](../ml/results/vm/results/test_pack/check.json), [../ml/scripts/make_test_pack.py](../ml/scripts/make_test_pack.py)

## 2026-12-11: Demo dropdown fix, image rebuilt and redeployed on uiu
- **Where:** uiu VM. **Done:** the example dropdown pre-selected the first example without filling the form; it now starts empty (and an empty selection is handled). Tested load+analyze inside the container (doc_reuse example → High with DOCUMENT_REUSED; clean → Low). Rebuilt, smoke test ALL PASS, re-exported `ml/dist/aastha-ml_0.1.0.tar.gz`, container restarted on the new image.

## 2026-12-11: Service deployed on the uiu VM, model cards written
- **Where:** uiu VM (Docker); cards written in the workspace.
- **Done:** container `aastha-ml` (image 0.1.0) runs on uiu with restart policy, 4 CPUs, bound to uiu localhost:8000, with a random HMAC key kept in uiu `~/AASTHA/.secrets/` (never in the repo). Health, `/docs` and `/demo` checked through the new tunnel script. Removed my stale failed container and dangling build images on uiu (3.4 GB). Wrote 6 model cards plus an index.
- **Outputs:** [../ml/model_cards/](../ml/model_cards/), [../ml/scripts/uiu_tunnel.sh](../ml/scripts/uiu_tunnel.sh), [../ml/STATE.md](../ml/STATE.md)

## 2026-12-11: NER + handwriting wired into the service, Docker image built on the uiu VM, hospital-matching fix
- **Where:** code in the workspace; tests and eval on the H200; Docker build and smoke test on the CPU VM `uiu` (offline). Local PC only edited files and relayed wheels; the local Docker build attempt was removed and C:/E: were cleaned of AASTHA files.
- **Done:**
  - BanglaBERT NER as fallback in `extract_fields`; new `POST /v1/documents/handwriting`; `/health` and `/v1/models` report NER/handwriting. eval_v6 unchanged (F1 0.971).
  - `sync_from_vm.sh` now mirrors the whole H200 project (results, logs, checkpoints, models).
  - uiu: installed docker.io + debootstrap; offline image from a debootstrap base and a 148-package pinned wheelhouse (`requirements-serve.lock.txt`). **Smoke test ALL PASS** (health, docs, demo, analyze, extract, handwriting 'Dancel').
  - Smoke test exposed junk/false hospital matches; fixed in `document_ai/extract.py` (generic-alias filter, word boundaries, distinctive-word check, span cleaning) with a new test. 20 tests pass; eval_v7 identical to v6.
- **Outputs:** [../ml/dist/aastha-ml_0.1.0.tar.gz](../ml/dist/) (2.04 GB), [../ml/results/docker/uiu_build_0.1.0.log](../ml/results/docker/uiu_build_0.1.0.log), [../ml/results/vm/results/eval_v7/](../ml/results/vm/results/eval_v7/), [../ml/Dockerfile.offline](../ml/Dockerfile.offline), [../ml/scripts/build_image_uiu.sh](../ml/scripts/build_image_uiu.sh), [../ml/STATE.md](../ml/STATE.md)

## 2026-12-10/11: Handwriting and NER fine-tunes, amount-bug fix, Gradio demo and Dockerfile
- **Where:** fine-tunes and evaluation ran on the H200 VM GPU/CPU. Kaggle was tried first, but every account was at its 2-GPU-session cap and later pushes stayed queued for hours. The local PC only pushed Kaggle kernels and relayed model weights and a pyarrow wheel, because the VM's outbound HTTPS is now blocked.
- **Done:**
  - Medicine-name classifier, ConvNeXt-tiny on Doctor's Handwritten Prescription BD: **test top-1 0.925 ± 0.005** over 3 seeds (EasyOCR + lexicon baseline: 0.542).
  - TrOCR-small on RxHandBD: **exact 0.536, CER 0.237** (zero-shot 0.173 / 0.512). TrOCR-base ran out of memory on the shared GPU.
  - BanglaBERT NER (PER/ORG/LOC) on B-NER + BLUGE: **test micro-F1 0.858 / 0.752**.
  - eval_v4 showed a regression (triage F1 0.865): phone numbers on the "Total" line were parsed as the amount. Fixed it and added a test (17 tests pass). **eval_v5 reaches F1 0.971, 2.7% false positives.**
  - Gradio demo (`aastha_ml/demo/app.py`, also at `/demo` in the API) with a pre-loaded synthetic case registry. `/v1/documents/extract` now OCRs images.
  - `Dockerfile` (full image with EasyOCR, or slim with `OCR=none`), `.dockerignore`, `docker-compose.yml`, and run instructions in `ml/README.md`. The image hasn't been built, since the VM has no Docker.
  - New `ml/scripts/kaggle_push.sh` (local push).
- **Outputs:** [../ml/results/handwriting/](../ml/results/handwriting/), [../ml/results/ner/](../ml/results/ner/), [../ml/results/vm/results/eval_v5/](../ml/results/vm/results/eval_v5/), [../ml/experiments/kaggle/](../ml/experiments/kaggle/), [../ml/src/aastha_ml/demo/app.py](../ml/src/aastha_ml/demo/app.py), [../ml/Dockerfile](../ml/Dockerfile), [../ml/STATE.md](../ml/STATE.md)
- **On the VM only (large):** checkpoints listed in [../ml/results/vm_checkpoints.txt](../ml/results/vm_checkpoints.txt).

## 2026-12-09: v0 ML service built, evaluated, and real data collected
- **Where:** code written in the workspace, then pushed to the VM. Tests, evaluation and downloads ran on the VM. The local PC only relayed Kaggle downloads (no compute).
- **Done:**
  - VM environment `~/AASTHA/.venv` (torch cu128 sees the H200 MIG slice).
  - `aastha_ml` package: API schemas, Bangla/Banglish text and amount parsing, HMAC IDs, cross-script name matching, field extraction, 256-bit pHash reuse detection, case registry and graph, noisy-OR risk with bilingual reasons, FastAPI app, synthetic generator, eval script. 11 tests pass.
  - Evaluation iterations on 1,000 synthetic campaigns:
    - v0: triage F1 0.58, 99.8% false positives. Causes: 64-bit pHash, cross-script names, loose duplicate rule.
    - v1: F1 0.80.
    - v2/v3: **F1 0.945**, 6.9% false positives.
  - Real-data search: no public BD fundraising-fraud dataset exists. Downloaded 8 component datasets (NER, handwritten prescriptions, national facility census, BD health dataset catalogue), all mirrored to `ml/data/external/`.
  - Built the national hospital gazetteer (14,146 facilities with Bangla names) and wired it into extraction.
  - Found that the VM blocks Hugging Face, GitHub and Google Cloud Storage, and wrote `relay_to_vm.sh` as the workaround.
- **Outputs:** [../ml/src/aastha_ml/](../ml/src/aastha_ml/), [../ml/results/eval/](../ml/results/eval/), [../ml/data/SOURCES.md](../ml/data/SOURCES.md), [../ml/STATE.md](../ml/STATE.md)
- **On the VM only (large):** `~/AASTHA/results/eval_v*/dataset.jsonl` (synthetic datasets with images, about 80 MB each).

## 2026-12-09: ML deliverable format decided
- **Where:** local (docs only).
- **Done:** decided the ML ships as a Dockerized FastAPI service that the website and mobile app reach through Spring Boot. No model files go into the clients. Listed the deliverables (Docker image, OpenAPI docs, JSON schemas, example calls, model cards, Gradio demo, evaluation report).
- **Context:** Swagotam does all ML alone, and teammates won't integrate until later.
- **Outputs:** [../integration/README.md](../integration/README.md)

## 2026-12-09: Workspace setup and compute access
- **Where:** local (file organization only) and the H200 VM (connection check only).
- **Done:**
  - Analyzed the 22-slide deck and wrote [project-brief.md](project-brief.md).
  - Created the folder structure and copied the skill pack into `.claude/` (28 skills, 4 agents).
  - Fixed slide 2 (Swagotam Malakar, 0112231068) in the workspace deck and in the OneDrive original.
  - Reframed the project as a software MVP, not a paper.
  - Connected to the VM and created `/home/suza/AASTHA/`.
  - Confirmed the Kaggle token file holds 10 tokens (accounts not yet verified).
- **Outputs:** [../CLAUDE.md](../CLAUDE.md), [../ml/STATE.md](../ml/STATE.md), [../ml/README.md](../ml/README.md)
- **VM resources:** one MIG 1g.18gb slice (about 7 GB free), 16 CPUs under heavy load, 677 GB disk free.
