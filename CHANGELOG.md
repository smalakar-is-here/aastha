# Changelog

All notable changes to **Project AASTHA** (UIU CSE Software Engineering Lab, Group 7 / Team Anirban) are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Experiment, not part of the service:** acceptance of handwritten medicine names corrected for words the reader has never seen (VSCA), with plan, code and results in `ml/experiments/vsca_v9/` and `ml/results/vsca_v9/`. On the test words it is a partial success: 85.6% of the accepted words are right for a target of 90% (usual cut-off: 81.5%).
- Result files of the evaluations of December 2026 (`ml/results/README.md` says what is there and what is not).

### Removed
- Dependabot. Package updates are made by hand; the weekly scan for known vulnerabilities stays.

## [0.6.0] - 2026-12-28

### Added
- **Background analysis:** `POST /v1/jobs` answers at once, `GET /v1/jobs` gives the result. The queue survives a restart, is shared by all instances, and holds the campaigns encrypted. A newer version of a campaign replaces the waiting one.
- **Module for the Spring Boot backend:** sends campaigns, repeats after failures, stores results in its own table, and gives them to verifiers and auditors only. The team writes one class, `CampaignEvidence`.
- **Panel for the verifier page**, in English and Bangla, with the question "What did you find out?".
- **Decisions of the verifiers:** `POST /v1/cases/{id}/decision`, and `GET /v1/decisions` as data for later training, without IDs and names.
- **Quality report and alarms:** `GET /v1/quality`, and Prometheus with `docker compose --profile monitoring up -d`.
- **Test on real appeals** (`ml/pilot/`): sheets without names for two reviewers who do not see the answers of the service, and a report with uncertainties.
- `AASTHA_HTTP_PORT` and `AASTHA_HTTPS_PORT` for the compose file, if ports 80 and 443 are taken.

### Changed
- `integration/frontend/mlAnalysis.ts` is now `frontend/src/types/mlAnalysis.ts`.
- Erasing a campaign also erases its waiting jobs, its result and the decision about it.

The models, rules and scores are those of 0.5.0.

### Fixed
- Reasons show names as text and not in brackets.
- The backup container did not start when the repository was cloned on Windows, because Git changed the line endings of `ml/scripts/backup.sh`. For 0.5.0 use the package on the release page, or clone `main` again.
- The tests of the smart contract run again (Node 22).

## [0.5.0] - 2026-12-28

### Added
- Several instances can use one PostgreSQL database. Each sees the campaigns of the others at once, and none is missed when two arrive at the same moment.
- Audit log: who analyzed or erased which campaign, when, with which result (`GET /v1/audit`).
- One JSON log line for each request with a request ID (`X-Request-ID`), and numbers for Prometheus at `/metrics`. Neither contains personal data.
- `ml/docker-compose.yml`: a tested daily backup with restore, HTTPS (`--profile https`), and a read-only container without extra rights.
- Exact package versions with checksums in the image, scans for known vulnerabilities on every push and every week, Dependabot, a load test (`integration/tests/load_test.py`).
- Signals `NOTHING_FOUND_IN_DOCS` and `DOC_EDITED` (the file says that a program such as Photoshop saved it).

### Changed
- **Never `low_concern`:** a campaign without documents, or with documents in which nothing was found, or with a file saved by an editing program.
- `COPIED_APPEAL` also finds long appeals with small changes (97% the same words), and the same words for another patient when a payment number is missing.
- Pictures must be JPG, PNG or WebP. Other formats are refused.
- `DELETE /v1/cases/{id}` keeps the bare ID, so that all instances forget the campaign, and in the audit log.

The models and their scores are those of 0.3.0. On the 10 test blocks 19 of 10,000 campaigns move from `low_concern` to `review_required` (14 honest, 5 faulty): `ml/results/copied_appeal_rule/`.

## [0.4.0] - 2026-12-28

### Added
- Campaigns can be saved in PostgreSQL or SQLite (`AASTHA_DATABASE_URL`) and are known again after a restart. `DELETE /v1/cases/{id}` erases one.
- API keys (`AASTHA_API_KEYS`, header `X-API-Key`), limits for the size and number of requests, and `AASTHA_ENV=production`, which refuses to start without secrets.
- PDF documents are read, by default the first 5 pages (`DOC_PARTLY_READ` if there are more).
- `ml/docker-compose.yml` starts the service with its own PostgreSQL. It now needs a `.env` file (`ml/.env.example`).
- Java client: API key, `DocumentInput.ofFile`, `eraseCampaign`.
- `COPIED_APPEAL`: an appeal with the same words as another campaign but a different payment number is at least `review_required`. Before, it could be `low_concern` when no illness was named.

### Changed
- A campaign sent again replaces its earlier version completely. Before, old hospital, payment and document links remained.
- Limits: 20 documents and 20 photos for a campaign, 20,000 characters of text, 64 million pixels for a picture.
- `/demo` does not exist when API keys are set.

### Fixed
- The service no longer stops at the start when the large models were cloned without Git LFS. It runs without them and says so.
- Campaigns analysed at the same moment could miss each other or fail.

The risk and link models and their scores are those of 0.3.0. `COPIED_APPEAL` is a fixed rule beside them.

## [0.3.0] - 2026-12-28

### Added
- `integration/ML_INTEGRATION_GUIDE.md`, a Java client for the team's Spring Boot backend, TypeScript types, real examples and a check of the running service.
- `/v1/analyze/*` accepts `patient_name`, `hospital`, `amount_bdt` and `diagnosis` from the campaign form. They replace what is read from the text.

### Changed
- `/v2/triage/monce-tri` refuses unknown fields (422). Before, a whole campaign sent there was answered with `AUTO_APPROVE` without being read.
- `/v1/analyze/*` now uses the link classifier and the monotone risk scorer of the clean evaluation by default. `AASTHA_ENGINE=standard` gives the engine of release 0.2.
- `xgboost` is now a required package of `aastha-ml`.

### Fixed
- A PDF or damaged file no longer ends in an error 500: a warning in a campaign, 422 for a single document.
- "খুব অসুস্থ" (very ill) after "আমার বাবা" is no longer read as a name.
- Names: spelling variants of the same person no longer raise a warning in most cases (honest Bangla appeals with a false name warning: 15.4% before, 0.63% now; Latin 9.6% before, 0.03% now).
- Illness and hospital names in Bangla are matched to their English forms more reliably.
- Phone numbers and other contact details are masked in stored appeal text.
- The service warns at start when `AASTHA_HMAC_KEY` is not set.

### Corrected
- Accuracy values of release 0.2.0 were too high and have been replaced or withdrawn. See `docs/CORRECTIONS_2026-12-26.md`.

## [0.2.0] - 2026-12-14

> The accuracy values listed under this release are superseded: `docs/CORRECTIONS_2026-12-26.md`.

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
