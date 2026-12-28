# IEEE 829 Master Test Plan — Project AASTHA `v0.2.0`

> **Notice, 26 December 2026.** The accuracy, automation and loss values in this document are superseded. They came from a benchmark that leaked the answer, from rules tuned on the test words, or from a simulation built on them. Do not quote them. Current values: [docs/CORRECTIONS_2026-12-26.md](../CORRECTIONS_2026-12-26.md).

**Document ID:** `AASTHA-MTP-IEEE829-v0.2.0`  
**Standard:** IEEE Std 829-2008 (Standard for Software and System Test Documentation)  
**Release Version:** `v0.2.0`  
**Date:** 2026-12-14  
**Organization:** United International University (UIU), Dept. of CSE — Software Engineering Lab, Group 7 (Team Anirban)  
**Tagline:** *Verify Before You Donate. Track After You Donate.*  
**Status:** Approved for `v0.2.0` Release Gate & December 15 Progress Update

---

## 1. Test Plan Identifier & Document Control

| Field | Value |
| --- | --- |
| Document Identifier | `AASTHA-MTP-IEEE829-v0.2.0` |
| System Under Test (SUT) | Project AASTHA `v0.2.0` Verification, Triage, Compliance, and Escrow Platform |
| Master QA Runner | `scripts/run_all_v020_checks.py` |
| Release Sign-Off Record | `tests/e2e/QA_SIGNOFF_REPORT_v0.2.0.md` |
| Baseline Reference | `v0.1.0` (2026-12-11) -> `v0.2.0` (2026-12-14) |

---

## 2. Introduction & References

### 2.1 Purpose
This Master Test Plan defines the verification strategy, automated test suites, pass/fail criteria, environment matrix, and release gate governance for **Project AASTHA `v0.2.0`**. Its primary objective is to provide deterministic, reproducible, one-command verification that all machine learning, adversarial security, clinical lexicon, Bangladesh PII compliance, human-in-the-loop (HITL) conformal calibration, flood-surge capacity, and release-hygiene requirements are satisfied prior to tagging and live demonstration.

### 2.2 Authoritative Project References
- Release Notes: `RELEASE_NOTES_v0.2.0.md`
- System Architecture: `docs/architecture/ARCHITECTURE_OVERVIEW_v0.2.0.md`
- API & Schema Contracts: `integration/api-contracts/openapi-v0.2.0.yaml`, `integration/schemas/*.schema.json`
- Threat Model & HMAC Protocol: `security/redteam/THREAT_MODEL_STRIDE.md`, `security/redteam/HMAC_ATTESTATION_PROTOCOL.md`
- Privacy & Governance: `docs/compliance/BANGLADESH_PII_REDACTION_POLICY.md`, `docs/compliance/AI_GOVERNANCE_AND_FAIRNESS_AUDIT.md`
- HITL Operations: `docs/hitl/HITL_SLA_AND_QUEUE_POLICY.md`, `docs/hitl/MODERATOR_PLAYBOOK_v0.2.0.md`
- Surge Capacity Report: `benchmarks/surge_sim/SURGE_CAPACITY_REPORT.md`
- Module Ownership: `docs/project_management/TEAM_ANIRBAN_MODULE_OWNERSHIP.md`

---

## 3. Scope: Test Items & Features

### 3.1 Test Items (In Scope)
1. **Core ML Verification Engine (`ml/src/aastha_ml/`):**
   - `MoNCE-Tri v3` strictly monotonic risk scorer (`risk/monce_tri.py`, `risk/scorer.py`).
   - `MondrianConformalTriage` ($\alpha = 0.03$) script-stratified (Bangla vs. Latin) 3-way HITL triage (`AUTO_APPROVE`, `HUMAN_REVIEW`, `AUTO_FLAG`; never auto-rejects).
   - `CW-ALG v3` confusion-weighted adaptive lexicon gate & OOV abstention (`document_ai/cw_alg.py`).
   - `Matcher-XGBoost` SNR gate (`payment_redirect >= 0.994`) & `Single_T20` fast-path (`case_linking/matcher.py`).
   - FastAPI `/v2/*` endpoints and backwards-compatible `/v1/*` endpoints (`api/app.py`).
2. **Adversarial Security & Red-Team Controls (`security/redteam/`):**
   - `HMAC-SHA256` `AttestationGuard` Sybil fake-benign-link defense (vectors S11, S12, S17: missing/forged/truncated/wrong-key signatures, multi-hop replay, cross-campaign transplant, reversed pair swap, edge flooding, expired TTL, clock-skew exploits, revoked `kid`, post-sign tampering).
   - 10,000-trial randomized monotonicity fuzzing across fraud indicators, document/image reuse, payment redirect, and OCR mismatch domains.
3. **Clinical Lexicon Data Assets (`ml/data/lexicons/`):**
   - `bd_essential_medicines_v020.json` ($\ge 60$ curated Bangladesh essential medicines) and `rx_confusion_weights.json`.
4. **Bangladesh Privacy & Compliance Guard (`docs/compliance/`):**
   - Regex detection and salted SHA-256 tokenization of 10/13/17-digit Bangladesh NIDs, `+8801[3-9]` / `01[3-9]` mobile/bKash/Nagad numbers, email addresses, and bank account numbers.
5. **HITL Conformal Operating-Point Calibrator (`docs/hitl/`):**
   - Verification of Mondrian $\alpha \in \{0.01, 0.03, 0.05, 0.10\}$ automation, recall, Bangla/Latin FPR, and 10-analyst queue wait projections.
6. **CPU Inference & 72-Hour Flood Surge Simulation (`benchmarks/surge_sim/`):**
   - Local CPU micro-benchmarks for `MoNCE-Tri v3` and `MatcherFastPathKernel` plus deterministic discrete-event simulation of a 1,000 campaigns/day, 72-hour flood surge (3,000 campaigns) across 10 analysts.
7. **End-to-End Release Pack Integrity (`tests/e2e/`):**
   - Zero unpublished paper leakage (no `.pdf`, `.tex`, `.bib`, `.cls`, `.bst`), YAML/JSON/SVG validity, Python bytecode compilation across all `.py` files, and required `v0.2.0` directory completeness.

### 3.2 Features Not to Be Tested in Offline QA Runner
- Live Polygon Amoy RPC broadcasting and gas settlement (tested separately via local Hardhat network `blockchain/test/AasthaMilestoneEscrow.test.js`).
- Live third-party Bangladesh payment rails (bKash, Nagad, SSLCommerz) and government NID verification APIs.
- GPU-bound TrOCR RxHand model retraining (verified separately on MIG 1g.18gb / Kaggle GPU Pack v2).

---

## 4. Test Strategy & Automated Suite Architecture

All automated Python verification gates are unified under the **One-Command Master QA Runner**:

```bash
python3 scripts/run_all_v020_checks.py
```

The runner sets `PYTHONPATH=ml/src`, executes all 8 canonical verification suites (and automatically discovers any additional `test_*.py` suites under `ml/tests/` and `tests/`), records per-suite wall-clock latency, prints a structured pass/fail summary table, and exits `0` **only if 100% of suites pass**.

### 4.1 Master Automated Test Suite Matrix

| ID | Suite Path | Test Level | Runner | Primary Verification Objective |
| --- | --- | --- | --- | --- |
| `TS-01` | `ml/tests/test_v020_sota_engine.py` | Unit & API Integration | `pytest` | 5,000-perturbation monotonicity, HMAC Sybil defense, Mondrian $\alpha=3\%$ triage, CW-ALG v3 OOV abstention, SNR gate (`>= 0.994`), FastAPI `/v2/*` & `/v1/*` TestClient |
| `TS-02` | `tests/e2e/test_e2e_v020_release_integrity.py` | E2E Release Integrity | `pytest` | Zero paper leakage (`.pdf`/`.tex`/`.bib`/`.cls`/`.bst`), YAML/JSON/SVG parsing, `py_compile` on all `.py` files, required `v0.2.0` directory layout |
| `TS-03` | `security/redteam/sybil_attack_regression_suite.py` | Security / Red-Team | `python3` | S11/S12/S17 Sybil fake-benign-link attacks, key rotation (`kid`), anti-replay nonce cache, TTL/clock-skew enforcement, capped discount (`<= 0.65`) |
| `TS-04` | `security/redteam/monotonicity_fuzz_tester.py` | Security / Fuzzing | `python3` | 10,000 randomized positive-evidence perturbations (2,500 per domain: fraud, image reuse, payment redirect, OCR mismatch) asserting 0 score & 0 tier-downgrade violations |
| `TS-05` | `ml/data/lexicons/validate_lexicon.py` | Data Integrity | `python3` | Schema integrity ($\ge 60$ entries), zero duplicate IDs/names/keys, confusion weights in `[0.0, 1.0]`, CW-ALG v3 OCR misread lookup sanity |
| `TS-06` | `docs/compliance/nid_and_rx_privacy_guard.py` | Privacy & Compliance | `python3` | Redaction & salted SHA-256 hashing of Bangladesh NIDs (10/13/17-digit), `+8801[3-9]`/`01[3-9]` phones, emails, and bank accounts |
| `TS-07` | `docs/hitl/conformal_threshold_calibrator.py` | HITL Calibration | `python3` | Verified Mondrian conformal operating-point table ($\alpha \in \{0.01, 0.03, 0.05, 0.10\}$) and 10-analyst surge queue wait output |
| `TS-08` | `benchmarks/surge_sim/run_surge_benchmark_v020.py` | Performance & Surge | `python3` | CPU fast-path latency/throughput micro-benchmarks and deterministic 72h, 1,000 campaigns/day flood-surge queue simulation |

### 4.2 Polyglot Companion Verification (CI / Component Level)
Outside the Python master runner, CI workflows (`.github/workflows/`) validate companion stack artifacts:
- **Backend Gateway (`backend/spring-boot-gateway/`):** Java 21 / Maven (`mvn test`) — WebFlux routing & `HmacAttestationService`.
- **Web Portal (`frontend/web-portal/`):** Node.js 20 / Next.js 15 (`npm run lint && npx tsc --noEmit`) — strict TypeScript DTOs.
- **Blockchain Escrow (`blockchain/`):** Hardhat (`npx hardhat test`) — `AasthaMilestoneEscrow.sol` milestone disbursement, verifier quorum, and donor refund invariants.
- **Mobile Client (`mobile/flutter-client/`):** Flutter 3.x (`flutter analyze && flutter test`) — Dart DTOs and transparency widgets.

---

## 5. Pass/Fail, Suspension, Resumption & Exit Criteria

### 5.1 Quantitative Item Pass/Fail Criteria

| Quality Dimension | Metric / Invariant | Mandatory Pass Threshold (`v0.2.0`) | Verified Reference |
| --- | --- | --- | --- |
| Overall QA Gate | Master runner suite pass rate | `100%` (`8/8` suites exit code `0`) | `scripts/run_all_v020_checks.py` |
| Monotonicity Safety | Score & tier downgrade violations | `0 / 5,000` (unit) and `0 / 10,000` (fuzz) | `0 / 100,000` benchmark |
| Sybil Resistance | S11 / S12 / S17 attack block rate | `100%` blocked; `100%` positive controls pass | Hardened `AttestationGuard` |
| Cross-Script Fairness | Mondrian $\alpha=0.03$ Bangla vs. Latin FPR | Both $\le 3.0\%$; zero auto-rejects | `1.06%` vs `1.43%` (`-0.26 pp` gap) |
| Triage Effectiveness | Automation rate & auto-flag recall ($\alpha=0.03$) | Automation $\ge 85\%$; Recall $\ge 85\%$ | `86.6%` auto / `87.9%` recall |
| Matcher SNR & Latency | `payment_redirect` gate & CPU p50 | Gate `>= 0.994`; p50 `< 1.0 ms` | `0.0644 ms` (`471.72x` speedup) |
| Flood Surge SLA | 72h, 1,000/day, 10-analyst mean wait | MoNCE-Tri mean wait $\le 0.25\text{ h}$ | `0.05 h` (vs. `113.55 h` manual) |
| Clinical Lexicon | Entry count, duplicates, weight bounds | $\ge 60$ entries, `0` duplicates, $w \in [0, 1]$ | `validate_lexicon.py` |
| Bangladesh PII Guard | Raw NID / phone / email leakage after redaction | `0` raw PII tokens remaining | `PII_GUARD_SELF_TEST_PASS` |
| Release Hygiene | Paper artifacts & syntax errors | `0` `.pdf`/`.tex`/`.bib`/`.cls`/`.bst`; `0` parse/compile errors | `test_e2e_v020_release_integrity.py` |

### 5.2 Suspension and Resumption Criteria
- **Suspension:** Testing or release promotion is immediately suspended if (a) any unpublished paper artifact is detected in `v020_release_pack/`, (b) any monotonicity violation (`> 0`) or Sybil attestation bypass occurs, (c) any `.py` module fails bytecode compilation or any OpenAPI/JSON schema fails parsing, or (d) PII redaction leaks raw NID/phone tokens.
- **Resumption:** Testing resumes only after the root cause is patched in source control and `python3 scripts/run_all_v020_checks.py` is re-executed from a clean environment.

### 5.3 Release Exit Criteria
`v0.2.0` is cleared for release tagging and live demonstration when:
1. `python3 scripts/run_all_v020_checks.py` exits with code `0` (`100%` pass across all suites).
2. `tests/e2e/QA_SIGNOFF_REPORT_v0.2.0.md` reflects PASS across all checks.
3. No Severity-1 (Critical) or Severity-2 (High) defects remain open.

---

## 6. Test Environment Matrix

| Tier / Profile | OS / Runtime | Key Dependencies | Used For |
| --- | --- | --- | --- |
| **Local QA / CI Runner** | Linux x86_64 (Debian/Ubuntu), Python `3.11+` | `pytest >= 9.0`, `fastapi`, `httpx`, `numpy`, `pyyaml`, `pydantic` | Master QA Runner (`TS-01`..`TS-08`) |
| **Containerized Serving** | Docker (`Dockerfile.ml.v020`, `docker-compose.v020.yml`) | CPU-only FastAPI ML service, PostgreSQL 16 (Flyway V1–V4), Redis 7, Prometheus, Grafana | Smoke & integration verification |
| **Backend Gateway** | JVM 21 (Temurin), Maven 3.9+ | Spring Boot 3 WebFlux, HMAC-SHA256 signer | Gateway unit/contract tests |
| **Web & Blockchain** | Node.js 20 LTS, npm | Next.js 15, TypeScript 5, Hardhat, Solidity `0.8.x` | Frontend typecheck & escrow tests |
| **Mobile Client** | Flutter 3.x / Dart 3.x | `http`, `flutter_test` | Mobile DTO & widget tests |
| **Offline ML Training** | NVIDIA MIG `1g.18gb` / Kaggle GPU Pack v2 | PyTorch, Transformers, XGBoost, LightGBM | Benchmark reproduction (`sota_1000r`) |

---

## 7. Responsibilities, Schedule & Risks

### 7.1 Roles & Responsibilities (Team Anirban — Group 7)
- **ML & Verification Leads:** Maintain `ml/src/aastha_ml/`, `ml/tests/test_v020_sota_engine.py`, and `ml/data/lexicons/`.
- **Security & Compliance Leads:** Maintain `security/redteam/` suites, `HMAC_ATTESTATION_PROTOCOL.md`, and `docs/compliance/nid_and_rx_privacy_guard.py`.
- **QA & Release Engineering:** Maintain `docs/se_lab/TEST_PLAN_IEEE829_v0.2.0.md`, `scripts/run_all_v020_checks.py`, and `tests/e2e/test_e2e_v020_release_integrity.py`.
- **Platform, Web, Mobile & Blockchain Leads:** Maintain gateway, portal, Flutter SDK, Flyway migrations, and `AasthaMilestoneEscrow.sol` contract compliance with `openapi-v0.2.0.yaml`.

### 7.2 Risks & Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Accidental inclusion of unpublished paper PDFs/LaTeX in public release pack | High (academic integrity) | Hard-gated by `TS-02` (`test_zero_unpublished_papers_in_pack`) on every QA run |
| Non-monotonic feature regression allowing fraudsters to game risk scores | High (fraud bypass) | Enforced by non-negative weights + 15,000 combined perturbation tests (`TS-01` + `TS-04`) |
| Sybil fake-benign-link injection reducing fraud scores | High (security) | Enforced by HMAC-SHA256 `AttestationGuard` + S11/S12/S17 regression suite (`TS-03`) |
| Cross-script bias penalizing Bangla campaigns over Latin campaigns | Medium (fairness) | Mondrian script-stratified conformal thresholds verified in `TS-01` and `TS-07` |
| Flood disaster surge overwhelming human moderators | High (availability) | 72h 1,000/day surge discrete-event benchmark verified in `TS-08` (`0.05 h` wait) |
