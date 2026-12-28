# Project AASTHA v0.2.0 — STRIDE Threat Model

> **Notice, 26 December 2026.** The accuracy, automation and loss values in this document are superseded. They came from a benchmark that leaked the answer, from rules tuned on the test words, or from a simulation built on them. Do not quote them. Current values: [docs/CORRECTIONS_2026-12-26.md](../../docs/CORRECTIONS_2026-12-26.md).

**System:** Project AASTHA (`v0.2.0`) — AI-Assisted Fundraising Verification and Blockchain-Based Accountability Platform  
**Team:** UIU CSE Software Engineering Lab, Group 7 (Team Anirban)  
**Date:** 2026-12-14  
**Scope:** FastAPI `/v2/*` ML Verification Engine (`MoNCE-Tri v3`, `CW-ALG v3` + TrOCR RxHand, `Matcher-XGBoost SNR Gate`, `Mondrian 3-Way HITL`), Moderator Attestation Service, and Polygon PoS / Amoy `AasthaMilestoneEscrow.sol` smart contract.

---

## 1. System Architecture & Trust Boundaries

| Boundary | From -> To | Crossing Data | Primary Security Controls |
|---|---|---|---|
| **TB-1 (Public Ingress)** | Campaign Creator / Donor -> API Gateway / FastAPI `/v2/*` | Appeal text (Bangla/Latin), prescriptions, invoices, payment numbers (bKash/Nagad/bank) | Rate limiting, TLS 1.3, schema validation (`openapi-v0.2.0.yaml`), file magic/size checks |
| **TB-2 (ML Inference)** | API Layer -> Document AI (`CW-ALG v3` + TrOCR) & `MoNCE-Tri v3` | Cropped Rx images, extracted entities, cross-campaign graph edges | Strictly monotonic feature scoring, SNR gate (`payment_redirect >= 0.994`), HMAC Sybil Guard |
| **TB-3 (HITL Moderation)** | Moderator Console -> Attestation Service | Moderator approvals, benign-link attestations, triage overrides | RBAC (`MODERATOR_ROLE`), HMAC-SHA256 signing (`kid`, `nonce`, `TTL`), immutable audit logs |
| **TB-4 (On-Chain Escrow)** | Backend Oracle / Moderator -> `AasthaMilestoneEscrow.sol` | `aiReportHash`, `riskScoreBps`, `triageDecision`, `linkPairHash`, `evidenceHash`, milestone disbursements | Role-gated functions (`AI_ORACLE_ROLE`, `MODERATOR_ROLE`, `ADMIN_ROLE`), CEI + reentrancy guard, wallet separation, zero PII on-chain |

---

## 2. STRIDE Threat Analysis Matrix

### S — Spoofing (Sybil Fake-Benign-Link Injection S11/S12/S17 & Identity Impersonation)
- **Threat Scenarios:**
  - **S11 (Single-Hop Forged Link):** A fraudster launches a campaign using reused documents or redirected bKash/Nagad numbers and injects a fabricated `same_case_consistent` benign link to a clean campaign to dilute risk.
  - **S12 (Multi-Hop Sybil Ring & Replay):** An attacker creates a ring of 25 sockpuppet campaigns to stack benign-link discounts, or replays/transplants a legitimate moderator attestation harvested from a real repeat-case pair `(C_A, C_B)` onto a fraudulent pair `(C_Fraud, C_B)`.
  - **S17 (Stale / Revoked Attestation):** An attacker submits an expired benign-link token, exploits clock skew with future timestamps, or uses a token signed under a retired/revoked key ID (`kid`).
  - **Wallet/Hospital Spoofing:** A campaign creator sets `hospitalWallet == beneficiaryWallet` to divert milestone payouts directly to themselves.
- **Impact:** Critical — Fraudulent campaigns suppress `MoNCE-Tri v3` scores below the Mondrian `AUTO_FLAG` threshold (`0.72` Bangla / `0.74` Latin) and siphon donor funds.
- **Mitigations Implemented (`v0.2.0`):**
  1. **HMAC-SHA256 `AttestationGuard`:** Benign-link discounts activate *only* after constant-time `hmac.compare_digest` verification against active/grace `kid` secrets, strict `(campaign_id, linked_campaign_id)` binding, single-use nonce anti-replay cache, and `TTL <= 900s` (`±30s` skew).
  2. **Bounded Logit Discount:** Even with multiple valid moderator attestations, `MonceTriScorer` caps the benign-link discount at `MAX_BENIGN_DISCOUNT = 0.65` logits so strong fraud signals (`DOCUMENT_REUSED`, `PAYMENT_REDIRECT`) cannot be masked.
  3. **Smart Contract Wallet Separation:** `AasthaMilestoneEscrow.sol` enforces `beneficiaryWallet != hospitalWallet` (`BeneficiaryAndHospitalMustDiffer`) and requires `MODERATOR_ROLE` for on-chain benign-link registration.
- **Verification:** `sybil_attack_regression_suite.py` (15/15 S11/S12/S17 attacks blocked = **100% block rate**).

### T — Tampering (Prescription Forgery, Invoice Manipulation & Adversarial Perturbation)
- **Threat Scenarios:**
  - Forged or photoshopped medical prescriptions, altered BDT cost estimates, or spliced hospital letterheads submitted to bypass OCR/NER consistency checks.
  - Adversarial feature-padding attacks where a fraudster adds noisy or contradictory fields hoping an unconstrained ML model will accidentally lower the predicted risk score (non-monotonicity exploit).
  - Post-signature tampering of benign-link JSON payloads (`moderator_id`, `linked_campaign_id`, `ttl_seconds`) in transit.
- **Impact:** High — Undetected inflated amounts or fabricated medical documentation lead to misallocated donations.
- **Mitigations Implemented (`v0.2.0`):**
  1. **Strict Monotonicity (`MoNCE-Tri v3`):** All 10 positive evidence weights are strictly non-negative with convex non-decreasing activation `_phi(x) = x + 0.15 * x^2`. Adding or strengthening any fraud, reuse, payment-redirect, or OCR-mismatch feature can *never* reduce the risk score or downgrade the HITL triage tier.
  2. **3-Way Selective Handwriting Triage (`CW-ALG v3` + TrOCR RxHand):** Unreadable or out-of-vocabulary tampered prescriptions trigger `DOC_UNREADABLE` / `OCR_MISMATCH` and route to `HUMAN_REVIEW` rather than silent acceptance.
  3. **Cross-Document Consistency & Perceptual Reuse Detection:** `consistency_signals` checks amount inflation (`> 15%` tolerance), hospital mismatch, patient name similarity (`< 75%`), and perceptual image hashing against historical campaigns.
  4. **Canonical MAC Binding:** All attestation fields are serialized into a domain-separated canonical string before HMAC-SHA256 signing; any byte alteration fails MAC verification.
- **Verification:** `monotonicity_fuzz_tester.py` (**0 / 10,000** score and triage monotonicity violations).

### R — Repudiation (Disbursement, Triage & Moderation Audit Disputes)
- **Threat Scenarios:**
  - A hospital or campaign creator denies receiving a milestone disbursement or claims a different receipt was approved.
  - A compromised or negligent moderator denies having approved a high-risk campaign or benign cross-campaign link.
  - The platform is accused of arbitrarily rejecting a campaign without human review.
- **Impact:** High — Loss of donor trust, legal/regulatory disputes, and inability to audit fraud post-mortems.
- **Mitigations Implemented (`v0.2.0`):**
  1. **On-Chain Hash Anchoring (`AasthaMilestoneEscrow.sol`):** Every AI triage report (`aiReportHash`), risk score (`riskScoreBps`), moderator approval (`verifiedByModerator`), benign-link attestation (`linkPairHash`, `evidenceHash`), and milestone payout (`receiptHash`, `releasedAt`) emits immutable EVM events on Polygon PoS / Amoy.
  2. **Never Auto-Reject Policy:** `AUTO_FLAG` strictly prioritizes human verification; all final rejection or approval actions require a signed `MODERATOR_ROLE` transaction or audit-logged decision with bilingual English/Bangla evidence explanations.

### I — Information Disclosure (NID, Medical Records & Donor/Beneficiary PII Leakage)
- **Threat Scenarios:**
  - Leakage of Bangladesh National ID (NID) numbers, patient medical diagnoses, prescription images, or mobile financial service (bKash/Nagad) phone numbers onto a public blockchain or unauthenticated API response.
  - Leakage of HMAC signing secrets (`AASTHA_ATTESTATION_SECRET` / `AASTHA_HMAC_KEY`) via logs, stack traces, or container environment dumps.
  - Timing side-channel attacks against HMAC verification to forge signatures byte-by-byte.
- **Impact:** Critical — Severe patient privacy harm, identity theft, and compromise of the Sybil attestation system.
- **Mitigations Implemented (`v0.2.0`):**
  1. **Zero PII On-Chain:** Only salted SHA-256 / Keccak-256 hashes (`aiReportHash`, `receiptHash`, `linkPairHash`, `evidenceHash`) are anchored in `AasthaMilestoneEscrow.sol`; raw prescriptions, NIDs, and patient names remain off-chain in encrypted object storage.
  2. **Constant-Time Verification & Secret Hygiene:** `hmac.compare_digest` eliminates timing side channels; signing keys are injected exclusively via secret manager / KMS (never committed to Git or logged).
  3. **Minimal Evidence Exposure:** Public donor views expose only verified status badges, milestone progress, and redacted hospital confirmations—never raw patient NIDs or full prescriptions.

### D — Denial of Service (1,000/day Disaster & Flood Campaign Surges)
- **Threat Scenarios:**
  - **Disaster Surge (e.g., Sylhet/Feni Monsoon Floods):** Legitimate campaign submissions spike to `>= 1,000 campaigns/day` (with burst peaks of 50+ req/min), or an adversary intentionally floods the `/v2/*` endpoint with high-resolution multi-page images to exhaust TrOCR GPU workers and starve human moderators.
  - **Graph Explosion / Cache Pollution:** An attacker floods unauthenticated invalid nonces to exhaust the anti-replay nonce cache or creates dense cross-campaign edges to slow `Matcher-XGBoost`.
- **Impact:** High — Delayed emergency medical/flood relief verification and moderator queue collapse.
- **Mitigations Implemented (`v0.2.0`):**
  1. **Fast CPU Scoring Path:** `Single_T20` + `MonoLogReg` achieves `0.0644 ms` p50 CPU latency (`471.72x` speedup over unpruned ensemble), easily sustaining `> 10,000` risk evaluations/sec on commodity CPU nodes.
  2. **Mondrian 3-Way HITL Load Shedding:** At $\alpha = 3\%$, `86.6%` of campaigns are cleanly automated (`AUTO_APPROVE` / `AUTO_FLAG` prioritization), leaving only `~13.4%` (`~134/day` at 1,000/day surge) in the `HUMAN_REVIEW` queue.
  3. **MAC-Before-Cache Ordering:** `HardenedAttestationGuard` verifies the HMAC-SHA256 signature *before* inserting a nonce into the replay cache, preventing unauthenticated nonce-table memory exhaustion.
  4. **Ingress Quotas & Async OCR Queue:** Per-IP/account rate limits, max image resolution caps, and decoupled GPU worker queues prevent TrOCR backpressure from blocking `/v2/score` or escrow status endpoints.

### E — Elevation of Privilege (HITL Bypass, Unauthorized Escrow Release & Smart Contract Exploits)
- **Threat Scenarios:**
  - A campaign creator or external caller invokes `recordAiTriage` or `releaseMilestone` on `AasthaMilestoneEscrow.sol` without holding `AI_ORACLE_ROLE` or `MODERATOR_ROLE`.
  - Reentrancy attack by a malicious contract acting as `hospitalWallet` or donor during `releaseMilestone` or `claimRefund`.
  - An `AUTO_FLAG` campaign attempts to trigger milestone disbursement without explicit `moderatorVerified == true` override.
- **Impact:** Critical — Direct theft of escrowed donor funds.
- **Mitigations Implemented (`v0.2.0`):**
  1. **Explicit RBAC:** `AasthaMilestoneEscrow.sol` separates `ADMIN_ROLE`, `AI_ORACLE_ROLE`, and `MODERATOR_ROLE`, reverting unauthorized calls with `UnauthorizedRole(role, account)`.
  2. **Checks-Effects-Interactions (CEI) + Reentrancy Lock:** All ETH/MATIC transfers occur strictly after state updates under `_reentrancyStatus` lock (`ReentrancyDetected`).
  3. **Triage-Gated Disbursement:** `releaseMilestone` reverts with `ReleaseNotAuthorizedByTriage` unless `triageDecision == AUTO_APPROVE` or `moderatorVerified == true`.

---

## 3. Residual Risk & Operational Recommendations

| ID | Residual Risk | Severity | Next-Step Hardening (v0.3.0) |
|---|---|---|---|
| **RR-01** | Compromised moderator account issuing valid malicious benign links | Medium | Require 2-of-3 multi-moderator quorum for links involving campaigns above BDT 500,000; monitor per-moderator attestation anomaly rates. |
| **RR-02** | Synthetic-to-production distribution shift on conformal thresholds | Medium | Recalibrate Mondrian `q_low` / `q_high` per script stratum (`bangla`, `latin`) monthly on verified production HITL labels. |
| **RR-03** | Single-key compromise before scheduled rotation | Low | Enforce 30-day automated KMS key rotation (`kid` ring) and instant emergency revocation broadcast (see `HMAC_ATTESTATION_PROTOCOL.md`). |
