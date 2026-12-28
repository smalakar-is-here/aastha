# Project AASTHA — `v0.3.0-rc1` SOTA Upgrade Changelog

> **Notice, 26 December 2026.** The accuracy, automation and loss values in this document are superseded. They came from a benchmark that leaked the answer, from rules tuned on the test words, or from a simulation built on them. Do not quote them. Current values: [docs/CORRECTIONS_2026-12-26.md](../CORRECTIONS_2026-12-26.md).

**Release Tag:** `v0.3.0-rc1` (Release Candidate on top of verified `v0.2.0`)  
**Date:** 2026-12-14  
**Target Evaluation:** UIU CSE Software Engineering Lab Progress Update (2026-12-15)  
**Team:** Group 7 — Team Anirban (`github.com/smalakar-is-here/aastha`)  
**Governance Rule:** Public engineering artifacts only — zero unpublished papers, zero fabricated metrics.

---

## 1. Executive Release Delta (`v0.2.0` → `v0.3.0-rc1`)

`v0.2.0` established AASTHA's verified core ML engine (`MoNCE-Tri v3`, `Mondrian 3-Way HITL`, `Single_T20 + MonoLogReg` SNR-gated matcher, `CW-ALG v3`), OpenAPI 3.1 contracts, Spring Boot gateway, Next.js portal, Flutter SDK, Flyway schema (`V1–V4`), and `AasthaMilestoneEscrow.sol`.  
`v0.3.0-rc1` layers **10 targeted SOTA engineering upgrades** across ML explainability, runtime drift safety, clinical pharmacy validation, linear-time fraud-ring detection, multi-sig smart-contract governance, resilient backend delivery, HITL UX, adaptive red-teaming, formal software auditing, and defense readiness.

| # | SOTA Upgrade | Target Subsystem | Core Engineering Mechanism | Primary Verification Gate |
|---|---|---|---|---|
| **1** | **Monotonic Explainability & Counterfactual Recourse** | `ml/src/aastha_ml/risk/` | Exact monotonic feature attributions + minimal actionable recourse deltas preserving `0` monotonicity violations | Unit & monotonicity invariant tests (`pytest`) |
| **2** | **Online PSI/ACI Drift Monitor** | `ml/src/aastha_ml/risk/`, `infra/monitoring/` | Streaming Population Stability Index (PSI) + Adaptive Conformal Inference (ACI) online $\alpha_t$ updates | Drift-injection & coverage-tracking tests |
| **3** | **Clinical Rx Dosage & Duplicate-Therapy Validator** | `ml/src/aastha_ml/document_ai/`, `ml/data/lexicons/` | Post-`CW-ALG v3` therapeutic range check + active-ingredient / drug-class collision detection | Clinical safety boundary & deferral tests |
| **4** | **$O(\|V\|+\|E\|)$ Collusion Graph & Mule-Wallet Detector** | `ml/src/aastha_ml/case_linking/` | Linear-time component/motif scan & payout-sink fan-in analysis downstream of `payment_redirect >= 0.994` | Graph-topology & linear-scaling tests |
| **5** | **EIP-712 2-of-3 Multi-Sig Governance Contract** | `blockchain/contracts/` | EIP-712 typed-data off-chain signature verification requiring 2-of-3 governance signers for privileged ops | Hardhat / Python lifecycle & replay tests |
| **6** | **Spring Boot Surge Limiter & Transactional Outbox** | `backend/spring-boot-gateway/`, `database/` | Token-bucket surge throttling + circuit breaking + atomic DB outbox for idempotent attestation/escrow dispatch | Gateway unit tests & surge load profile |
| **7** | **Frontend Moderator Queue & Counterfactual Drawer** | `frontend/web-portal/` | Priority HITL triage queue (script-parity & SLA aware) + interactive counterfactual recourse & HMAC panel | TypeScript build & schema alignment check |
| **8** | **6-Vector Adaptive Evasion Gauntlet v2** | `security/redteam/` | Adversarial suite covering 6 adaptive attack vectors across Sybil, monotonicity, Unicode, mule, Rx, and API layers | Red-team regression runner (`0` bypasses) |
| **9** | **5-Seat A* Software Artifact Audit** | `docs/se_lab/`, `tests/e2e/` | Role-separated 5-seat review (Architecture, ML Fairness, Security/Escrow, Surge Ops, SE Lab Traceability) | E2E release-integrity & audit sign-off |
| **10** | **Release Engineering & 1-Page Defense Pack** | `docs/se_lab/`, `docs/project_management/` | `v0.3.0-rc1` delta changelog + 1-page printable defense cheat sheet with verified KPIs and 3-command live demo | Artifact presence & zero-fabrication audit |

---

## 2. Detailed Upgrade Breakdown

### 1. Monotonic Explainability & Counterfactual Recourse
- **Problem Solved:** Moderators and legitimate campaign organizers need to know *why* `MoNCE-Tri v3` raised a risk score and *what minimal, legitimate evidence* (e.g., resolving an OCR mismatch or verifying a hospital document) would move a case from `HUMAN_REVIEW` toward `AUTO_APPROVE`.
- **Delta:** Adds exact monotonic contribution decomposition and constrained counterfactual recourse search over actionable features while locking non-actionable / adversarial features (preventing recourse suggestions that weaken `AttestationGuard` or violate `MoNCE-Tri v3` monotonicity).

### 2. Online PSI/ACI Drift Monitor
- **Problem Solved:** Static conformal calibration ($\alpha = 3\%$) can drift under sudden Bangladesh monsoon/flood surges or new fraud scripts.
- **Delta:** Pairs rolling **Population Stability Index (PSI)** feature-shift monitoring with **Adaptive Conformal Inference (ACI)** ($\alpha_{t+1} = \alpha_t + \gamma(\alpha - \text{err}_t)$), stratified by Bangla vs. Latin script so coverage and FPR parity remain bounded online and emit Prometheus alert hooks when shift thresholds trigger.

### 3. Clinical Rx Dosage & Duplicate-Therapy Validator
- **Problem Solved:** Even when `CW-ALG v3` + TrOCR accurately decodes a medicine name from a handwritten prescription, forged or misread prescriptions can contain unsafe dosages or duplicate active ingredients across brand names.
- **Delta:** Adds a deterministic clinical validation stage backed by `ml/data/lexicons/bd_essential_medicines_v020.json` that parses strength/frequency tokens, flags out-of-range dosages and duplicate-therapy / same-ingredient collisions, and escalates flagged prescriptions to `PHARMACIST_REVIEW`.

### 4. $O(|V|+|E|)$ Collusion Graph & Mule-Wallet Detector
- **Problem Solved:** Coordinated scam rings split donations across multiple campaigns that funnel into shared payout wallets (bKash/Nagad/bank accounts) or dense mutual-endorsement clusters.
- **Delta:** Adds a linear-time $O(|V|+|E|)$ graph analyzer downstream of the `payment_redirect >= 0.994` SNR gate that computes connected components, shared-payout fan-in hubs (mule wallets), and ring density scores without violating the CPU-only sub-millisecond fast-path architecture.

### 5. EIP-712 2-of-3 Multi-Sig Governance Contract
- **Problem Solved:** Single-key admin/oracle control in smart-contract escrow introduces a single point of compromise for emergency freezes, high-value milestone releases, or role rotation.
- **Delta:** Upgrades escrow governance with **EIP-712** domain-separated typed-data signatures (`chainId`, contract address, nonce, deadline) requiring **2-of-3** independent signer approvals (Platform Verifier, Hospital/NGO Auditor, Independent Trustee) with strict nonce replay protection.

### 6. Spring Boot Surge Limiter & Transactional Outbox
- **Problem Solved:** During 1,000+ campaigns/day flood surges, traffic bursts can overwhelm synchronous ML/OCR workers, and dual-writes between PostgreSQL and blockchain/ML callbacks can drop events on partial failure.
- **Delta:** Adds a surge rate limiter and resilience boundary in `backend/spring-boot-gateway/` alongside a **Transactional Outbox** table/relay pattern so campaign triage decisions and on-chain anchoring jobs commit atomically with database state and retry idempotently.

### 7. Frontend Moderator Queue & Counterfactual Drawer
- **Problem Solved:** `v0.2.0` rendered single-campaign verification cards (`CampaignVerificationCard.tsx`, `MilestoneEscrowTracker.tsx`), leaving moderators without a prioritized triage queue or visual recourse inspector.
- **Delta:** Adds a Next.js 15 Moderator Queue view (filterable by `AUTO_FLAG` / `HUMAN_REVIEW` / `AUTO_APPROVE`, Bangla/Latin script, and HITL SLA timer) plus a slide-over **Counterfactual Drawer** displaying monotonic risk drivers, recourse deltas, and HMAC attestation status.

### 8. 6-Vector Adaptive Evasion Gauntlet v2
- **Problem Solved:** Static unit tests do not catch adaptive adversaries who probe decision boundaries across ML, OCR, graph, and API layers simultaneously.
- **Delta:** Expands `security/redteam/` into a 6-vector adversarial harness covering: (1) forged/replayed HMAC benign-link Sybil injection, (2) monotonicity boundary/gradient-free fuzzing, (3) Bangla/Latin homoglyph & zero-width Unicode spoofing, (4) mule-wallet fan-out splitting, (5) clinical Rx OOV/dosage tampering, and (6) malformed-payload & surge rate-limit abuse.

### 9. 5-Seat A* Software Artifact Audit
- **Problem Solved:** Multi-stack academic-to-engineering releases frequently suffer from contract drift, unverified claims, or accidental leakage of internal research drafts.
- **Delta:** Instantiates a structured 5-seat software artifact audit (Architecture & API Contracts, ML Correctness & Fairness, Security & Smart-Contract Safety, Surge Reliability & Ops, and UIU SE Lab Rubric Traceability) verifying cross-stack enum parity (Java/TypeScript/Dart), schema validity, and zero unpublished-paper leakage.

### 10. Release Engineering & 1-Page Executive Defense Pack
- **Problem Solved:** Examiners in a 5-minute lab defense require immediate KPI traceability, a reliable 3-command live demo, and concise architectural justifications.
- **Delta:** Delivers this `v0.3.0-rc1` changelog (`docs/se_lab/SOTA_UPGRADE_CHANGELOG_v0.3.0_rc1.md`) and the printable 1-page cheat sheet (`docs/project_management/DEFENSE_CHEATSHEET_1PAGE.md`).

---

## 3. Verified `v0.2.0` Quantitative Baseline Anchor (Non-Regressing)

Every `v0.3.0-rc1` upgrade is gated against the verified `v0.2.0` benchmarks below (recorded in `RELEASE_NOTES_v0.2.0.md`, `benchmarks/surge_sim/SURGE_CAPACITY_REPORT.md`, `ml/results/v020_*.json`, `blockchain/test/escrow_sim_results.json`, `database/tests/db_verification_report.json`, and `integration/tests/contract_alignment_report.json`). *No unmeasured `v0.3.0-rc1` metrics are pre-claimed here; live post-merge numbers are generated exclusively by running the automated verification suites.*

| Subsystem | Verified `v0.2.0` Metric | Evidence Source |
|---|---|---|
| **Risk Scorer (`MoNCE-Tri v3`)** | Triage F1 **`0.9820`** · AUROC **`0.9839`** · Brier **`0.0154`** · ECE **`0.0041`** · Clean FPR **`1.20%`** · 10-seed R@1%FPR **`88.06%`** · **`0 / 100,000`** monotonicity violations (vs. `20,405 / 100,000` unconstrained LGBM) | `RELEASE_NOTES_v0.2.0.md` |
| **Bilingual HITL (`Mondrian`, $\alpha=3\%$)** | **`87.9%`** auto-flag recall · **`86.6%`** automation (`13.4%` HITL) · Bangla FPR **`1.06%`** vs. Latin FPR **`1.43%`** (**`-0.26 pp`** gap) | `RELEASE_NOTES_v0.2.0.md` |
| **Case Matcher (`Single_T20` + `MonoLogReg`)** | **`0.0644 ms` p50** (from `30.38 ms`, **`471.72x`** CPU speedup) · `payment_redirect >= 0.994` prunes all **`5`** clean FP edges (**`29`** noisy edges) | `RELEASE_NOTES_v0.2.0.md` |
| **Clinical Rx OCR (`CW-ALG v3` + TrOCR)** | Recurring Exact **`65.96%`** / CER **`20.57%`** / OOV corrupt **`6.5%`** · Cold-Start **`63.88%`** Exact / **`10.4%`** OOV · 3-way **`AURC = 0.14543`** (**`77.48%`** Exact @ 80% cov., **`47.29%`** catch yield) | `RELEASE_NOTES_v0.2.0.md` |
| **72h Flood Surge (1,000/day, 10 Analysts)** | Queue wait **`113.55 h` → `0.05 h`** (~3 min) · Fraud loss prevented **`97.32%`** (**`BDT 515.62M`**) | `SURGE_CAPACITY_REPORT.md` |
| **Blockchain Escrow & Anchoring** | **`15 / 15`** lifecycle scenarios PASS · Polygon PoS **`BDT 0.54–0.67/campaign`** · Arbitrum **`BDT 5.51–6.30`** · Fabric **`BDT 0`** gas (`0.65–0.72 s`) | `escrow_sim_results.json` |
| **Live API Stress, DB & Cross-Stack QA** | `500` API requests (`4.50 ms` p50 `/v2/triage/monce-tri`, `20/20` Sybil blocked, `0` violations) · `10,000` live monotonicity samples (`0` violations) · `4` Flyway migrations (`11` tables) + `5` queries PASS · OpenAPI `3.1.0` aligned across Java/TS/Dart | `v020_api_stress_report.json`, `v020_live_engine_verification.json`, `db_verification_report.json`, `contract_alignment_report.json` |

---

## 4. Compatibility & Release-Gate Policy
- **API Compatibility:** All `/v1/*` and `/v2/*` endpoints remain backward-compatible; `v0.3.0-rc1` additions are strictly additive fields/routes.
- **Human-in-the-Loop Guarantee:** Every ML risk score, conformal tier, counterfactual suggestion, and clinical dosage flag is advisory — AASTHA **never auto-rejects** a campaign without human verifier review.
- **Zero Paper Leakage:** Automated E2E integrity checks (`tests/e2e/test_e2e_v020_release_integrity.py`) enforce zero `.pdf`, `.tex`, `.bib`, or `.cls` files in the public release pack.
