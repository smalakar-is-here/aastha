# ML STATE

_Last updated: 2026-12-11_

## Approach
This is software, not research. We use pretrained models and existing libraries, combine them well for Bangla/BD medical fundraising, and fine-tune only where it pays off. Swagotam does all the ML alone. The deliverable is a Dockerized FastAPI service with docs, schemas and a Gradio demo (see `integration/README.md`).

## Compute and network (as of 2026-12-10)
- **VM:** `~/AASTHA/` holds `.venv` (torch 2.11 cu128, transformers 5.27, xgboost-cpu 3.4, gradio 6.3, easyocr, pyarrow), `code/`, `data/`, `results/`, `logs/`, `checkpoints/` (incl. `checkpoints/hf/` base weights) and `kaggle_kernels/`.
  - GPU: a shared MIG 1g.18gb slice. Other tenants use 11–13 GB, so we get **~4.5–6.5 GB**. That is enough for ConvNeXt-tiny, TrOCR-small and BanglaBERT-base, but **not TrOCR-base** (OOM).
  - MIG gotchas: `PYTORCH_CUDA_ALLOC_CONF=expandable_segments` → "operation not supported"; the CUDA xgboost build crashes, so use `xgboost-cpu`.
  - transformers 5 fetches "hub kernels" on `model.train()`, so set `USE_HUB_KERNELS=NO` when offline.
  - tmux `has-session -t name` matches by **prefix**, so use `-t =name`.
- **VM network:** Hugging Face, GitHub and Google Cloud Storage were already blocked. Since 2026-12-10 **all outbound HTTPS fails** (self-signed-certificate interception, then timeouts): no PyPI and no Kaggle API.
  - Workaround: the local PC moves bytes (`relay_to_vm.sh`, or curl + pscp for model files and wheels). TLS verification is never disabled.
- **Kaggle:** pushes now go from the **local PC** (`ml/scripts/kaggle_push.sh <slug> <probe|full> <token_line>`, token read from the OneDrive file, never printed).
  - On 2026-12-10 every account was at the 2-GPU-session cap (your other projects). Later pushes to #6 and #7 sat **QUEUED for hours**.
  - 3 probe kernels are still queued (`princedas44/aastha-hw-cls-dhp`, `princedas44/aastha-hw-trocr-rxhand`, `debiraniroy/aastha-hw-trocr-rxhand`); they are harmless and can be ignored.
- **CPU VM `uiu`** (`mdsu@10.100.110.16`, jump via H200; 8 CPU, 31 GB, no GPU): **builds the Docker image**. Has `docker.io` and `debootstrap` (installed with sudo). `~/AASTHA/{build,models,dist,logs}`; images `aastha-base:noble` (debootstrap noble minbase) and `aastha-ml:0.1.0`. Same Fortinet block as the H200 (PyPI, Docker Hub, GitHub, HF, Kaggle are DNS-blocked; apt over HTTP works), so the build is fully offline from a pinned wheelhouse relayed through workspace `tmp/wheelhouse2`.
- **Local PC:** no compute, **no local Docker, no files on C: or E:**. Only the G: workspace and the two VMs are used.

## Repository
- Private GitHub repo: https://github.com/smalakar-is-here/aastha (`main`). Models/weights via Git LFS; Docker image on release `v0.1.0`. `.claude/`, datasets, checkpoints, `ml/dist/`, `tmp/` are not pushed. Commit and push after each task (the Drive workspace stays the working copy).

## Scripts (`ml/scripts/`)
- `push_to_vm.sh` · `sync_from_vm.sh` (full incremental mirror of the H200 project) · `sync_data_from_vm.sh` · `relay_to_vm.sh` · `kaggle_push.sh`
- `uiu.sh` (run a command on uiu; `-s` gives a sudo helper that reads the password from the file, never printed) · `build_image_uiu.sh` (build + smoke test + export to `ml/dist/`) · `smoke_test.py` · `stage_models.py`
- `eval_pipeline.py` · `eval_ocr.py` · `eval_handwriting.py` · `train_matcher.py` · `build_gazetteer.py`
- Kernels in `ml/experiments/kaggle/<slug>/run.py` are portable: they run on Kaggle or the VM via `AASTHA_*` env vars.

## Plan / status
- [x] **M1** API contract v1 (`common/schemas.py`, `api/app.py`). `/v1/documents/extract` now OCRs `image_b64`; `/health` reports OCR status.
- [x] **M2** Synthetic generator (7 fault types, legitimate repeats).
- [x] **M3** Document → fields: EasyOCR (bn+en) primary, Tesseract fallback, plus rules and the national gazetteer (14,146 facilities).
- [x] **M4** Claim extraction: rules + gazetteer, with BanglaBERT NER as the fallback for names/hospitals the rules miss (`nlp/ner.py`, `AASTHA_NER=0` disables).
- [x] **M5** Reuse detection: 256-bit pHash.
- [x] **M6** Case linking: XGBoost matcher (xgb-v1) with TreeSHAP reasons; rules are the fallback.
- [x] **M7** Risk: noisy-OR with bilingual reasons and SHAP match reasons.
- [x] **M8** Gradio demo (`/demo`) and Docker image. **Image `aastha-ml:0.1.0` built on uiu from `Dockerfile.offline` + `requirements-serve.lock.txt` (148 pins, CPU torch); smoke test ALL PASS** (`results/docker/uiu_build_0.1.0.log`). Exported to `ml/dist/aastha-ml_0.1.0.tar.gz` (2.04 GB; `docker load -i` it, run with `-v <models>:/models:ro -p 8000:8000`). Models are mounted, not baked in (`ml/models/`, ~770 MB). Model cards in `ml/model_cards/`. **Running on uiu** as container `aastha-ml` (`--restart unless-stopped`, 4 CPUs, 12 GB, bound to uiu 127.0.0.1:8000, HMAC key in uiu `~/AASTHA/.secrets/aastha.env`). Open it on the PC with `bash ml/scripts/uiu_tunnel.sh` → http://localhost:8000/demo and /docs. Test pack (bills, handwriting, appeal scenarios with expected results) is built into the demo (examples + "Test files" tab) and at uiu `~/AASTHA/test_files`. Teammates work from home: access beyond uiu localhost is undecided (option: run the image locally from `ml/dist/` + `ml/models/`, or ask IT for a public port like the RDP one).
- [x] **Handwriting:** served at `POST /v1/documents/handwriting` (modes auto/page/word/medicine; ConvNeXt medicine classifier + TrOCR-small words; EasyOCR CRAFT boxes for full pages).

## Latest metrics (every number traces to a file)
- **Pipeline, eval_v6 (NER on) and eval_v7 (hospital-matching fix)**: report identical to eval_v5 below (`results/vm/results/eval_v7/report.md`). Tests: 20 pass on the H200 with models.
- **Pipeline, eval_v5** (1,000 synthetic campaigns, seed 7), `results/vm/results/eval_v5/report.md`:
  - **Triage F1 0.971** (P 0.962, R 0.981), false positives on clean campaigns 2.7% (v3: 0.945 / 6.9%).
  - Extraction: 1.0 for every field in every language, illness ≥ 0.99.
  - eval_v4 had regressed to F1 0.865 because a bKash/Nagad number on the appeal's "Total" line was read as the amount (English amount 0.466). This was fixed in `common/text.py`, with a test added.
- **Matcher xgb-v1**, `results/vm/results/matcher_v1/`: link macro-F1 0.965 vs rules 0.916; payment_redirect precision 0.595 → 0.880.
- **OCR, printed synthetic documents**, `results/ocr/SUMMARY.md`:
  - EasyOCR Bangla: amount 0.90–0.95, hospital 1.0, name 1.0, CER ≈ 4%.
  - EasyOCR English: hospital 0.95–0.975.
  - Tesseract Bangla: amount 0.83–0.90.
- **Handwritten medicine names, Doctor's Handwritten Prescription BD** (78 classes, real data), `results/handwriting/hw_cls_dhp_full/hw_cls_dhp.json`:
  - ConvNeXt-tiny **test top-1 0.925 ± 0.005** over 3 seeds; top-5 ≈ 0.966; macro-F1 ≈ 0.92.
  - The off-the-shelf EasyOCR + lexicon baseline gets 0.542 (`results/vm/results/handwriting_easyocr`).
  - 22 of 780 test images are byte-identical to train images; without them the score is the same, 0.925.
- **Handwritten word recognition, RxHandBD** (real data, 1,115 test words), `results/handwriting/hw_trocr_small_full/`:
  - TrOCR-small fine-tuned (20 epochs): **exact 0.536, CER 0.237**.
  - The same model zero-shot gets 0.173 / 0.512; the EasyOCR baseline gets 0.01 raw exact.
  - Lexicon snapping hurts (0.452) because 39% of test words never appear in train. Snap only on high-similarity matches.
- **Bangla NER, BanglaBERT**, `results/ner/ner_banglabert_full/ner_banglabert.json`:
  - B-NER test micro-F1 **0.858** (PER 0.875, ORG 0.764, LOC 0.892).
  - BLUGE test **0.752** (PER 0.753, ORG 0.713, LOC 0.779).
  - B-NER has no official split, so it uses a seeded 80/10/10 split after removing duplicate sentences (0 test sentences appear in train). 17 BLUGE test sentences appear verbatim in train. BLUGE tags pronouns as PER, which B-NER doesn't.

## Decisions
- 2026-12-09:
  - Software framing; no compute on the local PC; Swagotam works alone; deliverable is a Docker + FastAPI + Gradio service.
  - 256-bit pHash; the "same person" rule needs a name match plus another fact.
  - Synthetic data for the fraud logic, real data for the components.
- 2026-12-10:
  - When the Kaggle GPU is unavailable (cap reached or stuck in the queue), the fine-tunes run on the VM GPU instead. Kernels stay Kaggle-compatible.
  - TrOCR-**small** instead of base: base doesn't fit in the free VM memory.
  - NER label set is **PER / ORG / LOC** (patient, hospital, place). BLUGE's OBJ tag is dropped. The Towhid data is an entity list, not sentences, so it isn't used for training (could serve as a gazetteer).
  - The demo's synthetic examples send their document text, because the generator's bitmap-font images aren't OCR-readable; real uploads go through OCR.

- 2026-12-11:
  - Docker is built on the **uiu VM**, never the local PC. Offline build: debootstrap base + exact H200 `pip freeze` wheels installed `--no-deps` + `pip check` (pip's `--python-version` download still evaluates markers against local Python 3.13 and picked a broken gradio).
  - Hospital matching: gazetteer aliases made only of facility-type words ("care hospital", "জেনারেল হাসপাতাল") are dropped; national aliases must match on word boundaries; fuzzy hits must also agree on the distinctive words (রহমান ≠ হারুন). Unknown hospitals return the cleaned span (stop-word prefix cut, ≥2 words).

## Next
1. Hand the image + `integration/README.md` + `ml/model_cards/` to the backend team. Exposing the service beyond uiu's localhost (for teammates) needs a decision.
2. Evaluation report (consolidating the cards' numbers).
3. Real-appeal test set (50–100 public Facebook appeals, de-identified) to measure real-text accuracy.
4. Optional: TrOCR-base on Kaggle when the queue frees up; a fresh-subagent integrity audit of the fine-tune results (not run yet).

## Open questions
- What is the deadline, and which week of 14 are we in?
- The Mendeley datasets (BanglaNER-Corp, 600 bilingual prescriptions) need a manual browser download.
