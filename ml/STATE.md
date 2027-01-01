# ML STATE

_Last updated: 2027-01-02 (version 0.6.0 is current; experiment on accepting handwritten words added)_

## Experiment: accepting handwritten words when the vocabulary changes (2027-01-02, not in the service)
- Plan, code and all results: [experiments/vsca_v9/README.md](experiments/vsca_v9/README.md), [results/vsca_v9/](results/vsca_v9/).
- **Method (VSCA):** estimates without labels how many words of a batch the reader has never seen, and corrects the cut-off for accepting readings.
- **Training blocks, target 90%:** the hardest block reaches 88.3% right; 68.8% with the confidence of the readers.
- **Test words, scored once: partial success.** 48.7% accepted, 85.6% right (confidence: 81.5%). The plan had asked for 88%.
- **Training on accepted words** helps on the training blocks (+1.4 points; +2.2 with the uncorrected score, which is the better filter), but brings no significant gain on the test images (683 instead of 675 of 1,115 words, p = 0.27).
- 142 training labels of RxHandBD are probably wrong: [results/vsca_v9/label_check.csv](results/vsca_v9/label_check.csv), not checked by a person yet.
- Do not use the test words of RxHandBD to choose a model.

## Version 0.6.0 (2026-12-28, current)
- Background jobs, decisions of the verifiers, quality report and alarms, module for the Spring Boot backend, panel for the verifier page, kit for the test on real appeals. Models, rules and scores are those of 0.5.0.
- **The website cannot use it completely yet:** no branch of the team's repository has campaigns in the backend. When they exist, one class (`CampaignEvidence`) connects them. Until then the module is tested with invented campaigns against the real service and PostgreSQL, and the panel in a browser with recorded answers.
- Thresholds of the alarms (10 points, p < 0.001, at least 30 and 100 analyses) are chosen by reasoning, not measured: no real traffic exists.
- Do not train on `GET /v1/decisions` without care: the verifiers saw the answer of the service first.

## Version 0.5.0 (2026-12-28)
- Several instances on one database, audit log, metrics, HTTPS, backups with a tested restore, pinned packages, vulnerability scans, load test. Stricter fixed rules, see `CHANGELOG.md` and [results/copied_appeal_rule/](results/copied_appeal_rule/README.md).
- **Still open, cannot be solved by code alone:** no test on real appeals; no independent security test; 5.6% of the faulty test campaigns are `low_concern`; a well-made forged document is not recognised; a rewritten appeal is not recognised as a copy.

## Version 0.4.0 (2026-12-28)
- Added: campaigns saved in PostgreSQL or SQLite, API keys with limits, PDF reading, erasure of a campaign, compose file with database. The risk and link models are those of 0.3.0; the example campaigns get the same scores.
- Checked on GitHub Actions: test suite with a real PostgreSQL; Docker image with OCR, API key and PostgreSQL, also after replacing the containers and with the database stopped; Java client with a PDF.
- **Fixed rule `COPIED_APPEAL`:** the same words as another campaign but a different payment number is at least `review_required`. The models alone gave `low_concern` when no illness could be read (link probability 0.79, reported from 0.90); 0.3.0 still does. On the 10 test blocks the scores are unchanged and 1 of 10,000 campaigns changes its level: [results/copied_appeal_rule/](results/copied_appeal_rule/README.md).
- Known limits: one instance only, no HTTPS in the service, no test on real appeals. The offline image needs three more wheels (end of `requirements-serve.lock.txt`).

## Integration with the website (2026-12-28, version 0.3.0)
- The team works in `mahmudul286/Aastha` (Spring Boot 4.2, Next.js). Their backend had no call to the ML service yet. Guide, Java client, TypeScript types, examples and check: [../integration/ML_INTEGRATION_GUIDE.md](../integration/ML_INTEGRATION_GUIDE.md).
- Endpoint for the website: `/v1/analyze/campaign`, with the fields of the campaign form. The published `/v2` contract, Postman collection and gateway never matched the service.
- Checked on `uiu` with OCR and all models: 123 tests passed, 2 skipped; `integration/tests/check_ml_service.py` passed. First bill picture: 29 s on 2 cores.
- Known limits of 0.3.0: no PDF, cases are kept in memory only (send them again after a restart), an appeal without documents can still be `low_concern` (signal `NO_EVIDENCE`), no test on real appeals.
- Datasets used by the shipped models: NHFCBD-2025, B-NER, BLUGE, DHP-BD, RxHandBD, and generated campaigns. `bd_medicines` was used in the evaluation of handwriting only.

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
- **CPU VM `uiu`** (8 CPU, 31 GB RAM, no GPU): **builds and hosts the Docker image**. Runs `docker.io` and `debootstrap` under `~/AASTHA/{build,models,dist,logs}` with offline base `aastha-base:noble` and pinned wheelhouse (`tmp/wheelhouse2`). Same Fortinet DNS block as H200 (PyPI, Docker Hub, GitHub, HF, Kaggle blocked; apt over HTTP works).
- **Local PC:** No compute, **no local Docker, no project files on C: or E:**. Only the Drive workspace and the two VMs are used.

## Repository
- Public GitHub repo: https://github.com/smalakar-is-here/aastha (`main`). Serving models/weights via Git LFS; Docker images at `ghcr.io/smalakar-is-here/aastha-ml`. `.claude/`, raw third-party datasets, training checkpoints, `ml/dist/`, and `tmp/` remain excluded from git.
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

> The accuracy values in this list are superseded: `docs/CORRECTIONS_2026-12-26.md`.
- [x] **M1–M8 (`v0.1.0` baseline)** FastAPI `/v1/*`, synthetic generator (7 fault types + legitimate repeats), EasyOCR/Tesseract + 14,146-facility gazetteer, BanglaBERT NER fallback, 256-bit pHash reuse detection, `xgb-v1` matcher + TreeSHAP, noisy-OR risk scorer, ConvNeXt-tiny + TrOCR-small handwriting endpoint, Gradio `/demo`, offline Docker image `aastha-ml:0.1.0` on `uiu`.
- [x] **M9 `MoNCE-Tri v3` Risk Scorer (`v0.2.0`)** Replaced uncalibrated hand-set `noisy-or-v0` with a calibrated, strictly monotonic risk scorer (`0 / 100,000` monotonicity violations vs. `20,405 / 100,000` unconstrained LightGBM), cutting clean FPR from `2.7%` to `1.20%` and lifting F1 to `0.9820`.
- [x] **M10 `Mondrian 3-Way HITL` Conformal Triage (`v0.2.0`)** Script-stratified (Bangla vs. Latin) 3-way conformal triage at $\alpha = 3\%$ (`auto-clear` / `human-review` / `auto-flag`, never auto-reject) achieving `87.9%` auto-flag recall, `86.6%` automation, and `-0.26 pp` cross-script FPR parity gap.
- [x] **M11 `Matcher SNR Gate` + Fast-Path + `HMAC Sybil Guard` (`v0.2.0`)** Added `payment_redirect >= 0.994` SNR gate (pruning all 5 clean FP edges and 29 noisy edges), `Single_T20` + `MonoLogReg` fast-path (`471.72x` CPU speedup: `30.38 ms -> 0.0644 ms` p50), and HMAC-verified Sybil guard against fake-benign-link graph poisoning.
- [x] **M12 `CW-ALG v3` + TrOCR RxHand Selective Triage (`v0.2.0`)** Upgraded prescription word decoding with Confidence-Weighted Adaptive Lexicon Gating (`CW-ALG v3`) and 3-way selective triage (`AURC = 0.14543`, `77.48%` Exact / `11.79%` CER at 80% coverage, `47.29%` error catch yield) while staying within MIG 1g.18gb memory limits.
- [x] **M13 FastAPI `/v2/*` + OpenAPI 3.1 + JSON Schemas + `pytest` Suite (`v0.2.0`)** Exposed `/v2/*` endpoints returning calibrated risk probabilities, Mondrian triage tiers, SNR-gated matcher links, Sybil guard flags, and CW-ALG v3 selective triage outputs, validated by an expanded `pytest` regression suite and strict schemas in `integration/`.
- [x] **M14 Blockchain Escrow + Live Interactive Dashboard (`v0.2.0`)** Added Solidity Milestone Escrow contract (`blockchain/`) and standalone interactive dashboard (`docs/demo/aastha_v020_live_dashboard.html`) for the Dec 15 progress update.

## Final benchmark round (2026-12-26, use these numbers for links and risk)
Results: `ml/results/clean_eval_v8b/` (first round: `ml/results/clean_eval_v8/`); models: `ml/checkpoints/clean_eval_v8b/risk_models.pkl`; protocol: [experiments/clean_eval_v8b/README.md](experiments/clean_eval_v8b/README.md).
- Risk, recall at 5% false alarms: `xgb_mono` 66.8% [63.7, 70.0], Noisy-OR 43.2%, formula in the service 38.1%. Links macro-F1 0.902, rules 0.821.
- Formula in the service at its cut-off 0.30: recall 81.8%, false alarms 11.7%, F1 0.822.
- False alarms, Bangla minus Latin: +0.3 points [-1.0, 1.7]. In the first round it was +1.6 points; the causes were corrected in the service.
- The evaluated link classifier and scorer are the **default** of `/v1/analyze/*` since 28 December 2026 (`ml/src/aastha_ml/risk/evaluated.py`; back with `AASTHA_ENGINE=standard`). `/v2/triage/monce-tri`, which the backend calls, still uses the fixed-weight formula. `payment_redirect` needs two payment numbers (rule added 28 December). Tests: 118 passed, 2 skipped.
- **The H200 server is being destroyed (notice of 28 December 2026).** Do not start anything there. `uiu` was reached through it. Server-only files: `ml/data/external/h200_final_2026-12-28/`. Same links, scores and routes as in the evaluation on 1,000 campaigns.

## Handwriting, final test (2026-12-27, scored once; use these numbers for the best models)
Results: `ml/results/sota_v8/` (`final_test_dhp.json`, `final_test_rx.json`); protocol: [experiments/sota_v8/README.md](experiments/sota_v8/README.md); weights: `ml/checkpoints/sota_v8/` (not in git). These models need a GPU and are **not** in the service.

| Dataset | New models | Small models of the service | Best result found from others |
|---|---|---|---|
| DHP-BD, 780 test images | **98.1%** (TrOCR-large, TrOCR-base, ConvNeXt V2-base, ConvNeXt-small; TrOCR-large alone: also 98.1%) | 92.5% | 96.6% public, 89.8% peer-reviewed |
| RxHandBD, 1,115 test words | **63.1%** (TrOCR-large, TrOCR-base, Qwen3-VL-4B; TrOCR-large alone: 61.8%) | 59.8% with the correction rule | 53.4% public, none peer-reviewed |

- The confidence cut-offs do not transfer on RxHandBD: set for 90% right, they give 82.8% on the test words. Keep the look at the image.
- What others report and why some higher values are not comparable: `research/papers/main_paper/PUBLISHED_RESULTS_2026-12-27.md`.

## Clean evaluation for paper version 7 (2026-12-26; still valid for handwriting, bills and computing time)
Settings chosen on tuning data and written to a file, then one final test. Scripts and seeds: [experiments/clean_eval_v7/README.md](experiments/clean_eval_v7/README.md); results: `ml/results/clean_eval_v7/`; models: `ml/checkpoints/clean_eval_v7/`; paper: `research/papers/main_paper/AASTHA_Main_Paper_IEEE_Access_2026_v7.pdf`.

| Part | Result | Compared with |
|---|---|---|
| Handwritten words, RxHandBD (1,115 test words) | **59.8%** exact with the correction rule (95% CI 56.9 to 62.7) | 53.6% reader alone; 65.96% in `v0.2.0` was tuned on the test words |
| Medicine classifier, DHP-BD | 92.5% ± 0.5 | 89.0% best peer-reviewed, 93.2% public model without review |
| Amounts on rendered bills | English 99.2%, Bangla 86.7% | Bangla 51.7% as read, 88.3% by joining digits alone |
| Links, 10,000 synthetic campaigns | macro-F1 **0.886** | rules 0.792 |
| Risk, recall at 5% false alarms | **57.4%** ± 5.7 (one monotone XGBoost) | stack of five 56.5%, logistic 46.4%, Noisy-OR 30.0%, shipped formula 29.1% |
| 3,000 campaigns with 176 faulty ones | 180 flagged, 94 of them honest | |

- The `v0.1.0`/`v0.2.0` benchmark gives the label away (`DOC_UNREADABLE` marks every stolen document, `NO_EVIDENCE` every re-post). F1 0.97 to 0.98 must not be quoted as performance.
- Synthetic data only. No claim about real appeals.
- Faults found then, **corrected on 2026-12-26**: `_NAME_PATTERNS` in `document_ai/extract.py` cuts "Md. Habib Ali" to "Md" (corrected pattern in `experiments/clean_eval_v7/service_fixes.py`); `CaseRecord.text` in `pipeline.py` keeps the appeal text with phone numbers; honest Bangla campaigns are flagged more often (5.2% against 3.2%) because names are compared across scripts.

## Older metrics (`v0.2.0`, 1,000-round + 8-track verification in `ml/results/sota_1000r/`)

> **Caveats found on 2026-12-26** (details: [../research/SUBMISSION_READINESS_2026-12-26.md](../research/SUBMISSION_READINESS_2026-12-26.md)). The figures below are unchanged but should not be quoted without these:
> - **88.06% Recall@1%FPR** comes from an earlier run. The later file in `ml/results/sota_1000r/` gives 80.57%, below v2's 84.05%.
> - **0/100,000 violations** was measured on v2. v3 was checked on 11,000.
> - **F1 0.9820 and FPR 1.20%** are one seed. The ten-seed means are about 0.980 and 1.4-1.5%.
> - **65.96% exact match** was tuned and tested on the same 1,115 words, with a lexicon drawn from the test labels.
> - **77.48% exact match** used the v2 gate and is not brand-disjoint. The brand-disjoint figure is 68.4%.
> - **471.72x** compares two different models and excludes OCR.
> - All campaign and pair results are on synthetic data.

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

- **2026-12-26 (paper version 7):** one monotone XGBoost instead of the stack, links of the kind "same case" never lower the risk, new link classifier trained on the corrected generator. This holds for the paper; the service code still has the `v0.2.0` rule and models, and the container on `uiu` still runs image 0.1.0 (Noisy-OR).

## Next
0. Paper version 7: the author fills in the red places; then decide on the old numbers in the README, website, dashboard and release notes, on the three service faults above, and on installing the new models.
1. Present the `v0.2.0` progress update deck and live dashboard (`docs/demo/aastha_v020_live_dashboard.html`) on **2026-12-15**.
2. Rebuild and deploy `aastha-ml:0.2.0` on the `uiu` CPU VM via `build_image_uiu.sh` and attach the exported tarball to GitHub Release `v0.2.0`.
3. Hand off `integration/api-contracts/openapi-v0.2.0.yaml`, `integration/schemas/`, and `blockchain/` Milestone Escrow ABI to the Spring Boot backend and web/mobile frontend teams.
4. Collect a de-identified real-appeal validation set (50–100 public Bangladesh medical appeals) to calibrate verifier feedback in `v0.3.0`.

## Open questions
- Exposing the `uiu` container beyond localhost (VPN, reverse proxy, or IT port forwarding) for remote teammate integration testing.
- Manual browser download for Mendeley datasets (`BanglaNER-Corp`, 600 bilingual prescriptions) if needed for future `v0.3.0` fine-tuning.
