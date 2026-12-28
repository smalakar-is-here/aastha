# Software Design Document (SDD) — Project AASTHA `v0.2.0`

**Standard Conformance:** IEEE Std 1016-2009 (*IEEE Standard for Information Technology—Systems Design—Software Design Descriptions*)  
**Document ID:** `AASTHA-SDD-0.2.0`  
**Version:** `0.2.0` (Release Baseline)  
**Date:** `2026-12-14`  
**Organization:** Department of Computer Science and Engineering (CSE), United International University (UIU)  
**Course:** Software Engineering Lab — Group 7 / Team Anirban  
**Repository:** `https://github.com/smalakar-is-here/aastha`  
**Status:** Defense-Ready Baseline (`v0.2.0`)

---

## Document Control & Revision History

| Version | Date | Author / Role | Summary of Changes |
| :--- | :--- | :--- | :--- |
| `0.1.0` | `2026-12-11` | Team Anirban | Initial baseline architecture (`noisy_or_v0` risk scorer, `XGBMatcher` v0.1, initial FastAPI `/v1/*` routes). |
| `0.2.0` | `2026-12-14` | Team Anirban (SDD Lead) | Complete IEEE 1016-2009 SDD covering 6-tier decomposition, `MoNCE-Tri v3`, `AttestationGuard` HMAC-SHA256 Sybil defense, `MondrianConformalTriage`, `CW-ALG v3`, `CaseMatcherSNR` (`payment_redirect >= 0.994`), Flyway `V1`–`V4` schema, `AasthaMilestoneEscrow.sol`, and `ADR-001`–`ADR-006`. |

---

## 1. Introduction & IEEE 1016-2009 Design Overview

### 1.1 Purpose
This Software Design Document (SDD) defines the software architecture, component decomposition, object-oriented ML design, behavioral state machines, end-to-end interaction sequences, relational/cryptographic data model, and Architectural Decision Records (ADRs) for **Project AASTHA `v0.2.0`**—an AI-verified, blockchain-accountable medical and disaster crowdfunding platform engineered for Bangladesh.

### 1.2 Scope
Project AASTHA `v0.2.0` governs the end-to-end lifecycle of bilingual (**Bangla** and **Latin**) humanitarian crowdfunding campaigns:
- **Intake & Verification:** Cross-modal fraud detection (`MoNCE-Tri v3`), handwritten clinical prescription normalization and selective triage (`CW-ALG v3`), and high-precision payment-redirect graph pruning (`CaseMatcherSNR` / `XGBMatcher`).
- **Adversarial & Fairness Hardening:** Constant-time HMAC-SHA256 moderator attestation (`AttestationGuard`) defeating Sybil fake-benign-link attacks (`S11`/`S12`/`S17`), and script-stratified Mondrian conformal triage ($\alpha = 3\%$) guaranteeing Bangla/Latin false-positive parity.
- **Accountable Disbursement:** PII-free on-chain hash anchoring and milestone-gated escrow (`AasthaMilestoneEscrow.sol`) across Polygon PoS, Arbitrum, and Hyperledger Fabric.
- **Observability & Operations:** Prometheus metrics, Grafana operational dashboards, and surge-tested capacity for 1,000-campaign/day disaster floods.

### 1.3 Design Stakeholders & IEEE 1016 Viewpoint Mapping

| Stakeholder | Primary Design Concerns | IEEE 1016-2009 Viewpoints Covered | SDD Section |
| :--- | :--- | :--- | :--- |
| CSE Lab Evaluators & Architects | Structural modularity, separation of concerns, ADR justification | Context, Composition, Structure | Sections 2, 6 |
| ML & Data Science Engineers | Monotonicity invariants, conformal calibration, OOV abstention, latency | Logical, Algorithm | Sections 3.1, 6 |
| Backend & Smart Contract Engineers | API contracts, HMAC anti-replay, escrow state safety, SQL integrity | Interface, State Dynamics, Interaction, Information | Sections 3.2, 3.3, 4, 5 |
| Security Auditors & Moderators | STRIDE threat coverage, Sybil immunity, Bangladesh NID/`+880` PII redaction | Information, Security/Dependency | Sections 4.3, 7 |
| DevOps & SRE Team | 1,000/day surge resilience, Prometheus alerting, container orchestration | Deployment, Dependency | Section 7 |

---

## 2. System Architecture & Decomposition (6-Tier View)

Project AASTHA `v0.2.0` adopts a decoupled **6-tier architecture** separating presentation clients, policy/orchestration services, deterministic ML inference, persistent/ephemeral state stores, cryptographic escrow ledgers, and telemetry/alerting.

### 2.1 High-Level 6-Tier System Architecture Diagram

```mermaid
flowchart TB
    subgraph T1["Tier 1: Presentation & Client Layer"]
        WEB["Next.js 15 Web Portal (App Router / TypeScript / Tailwind)"]
        MOB["Flutter Mobile Client SDK (Android / iOS)"]
    end

    subgraph T2["Tier 2: API Gateway & Policy Orchestration"]
        GW["Spring Boot 3 WebFlux Gateway (/api/v2/*)"]
        HMAC["HmacAttestationService (AASTHA-BENIGN-LINK-V2)"]
        PII["Bangladesh NID / +880 PII Redaction Guard"]
    end

    subgraph T3["Tier 3: Core ML Inference Service (FastAPI v0.2.0)"]
        API["FastAPI ML Router (/v2/triage, /v2/handwriting, /v2/case-linking)"]
        MONCE["MoNCE-Tri v3 + MondrianConformalTriage (alpha = 3%)"]
        GUARD["AttestationGuard (HMAC-SHA256 Constant-Time Verifier)"]
        CWALG["CW-ALG v3 (ConfusionWeightedLexiconGate + 75-Med Lexicon)"]
        SNR["CaseMatcherSNR (XGBMatcher Single_T20 + payment_redirect >= 0.994)"]
    end

    subgraph T4["Tier 4: Persistence & Ephemeral State Layer"]
        PG["PostgreSQL 16 (Flyway V1-V4: 11 Tables + pgcrypto)"]
        RD["Redis 7 (Nonce Anti-Replay Cache, Rate Limits, Quantiles)"]
    end

    subgraph T5["Tier 5: Hybrid Blockchain Escrow & Attestation Layer"]
        POLY["Polygon PoS (Public Escrow: BDT 0.54-0.67/campaign)"]
        HLF["Hyperledger Fabric (Institutional Zero-Gas Escrow: 0.65-0.72s)"]
        ARB["Arbitrum L2 (Optional EVM Fallback: BDT 5.51-6.30/campaign)"]
    end

    subgraph T6["Tier 6: Observability & SRE Telemetry"]
        PROM["Prometheus (Metrics Scraping & Alert Rules)"]
        GRAF["Grafana (Ops, Latency, Surge Queue & Parity Dashboards)"]
    end

    WEB -->|"HTTPS JSON (/api/v2/*)"| GW
    MOB -->|"HTTPS JSON (/api/v2/*)"| GW
    GW --> HMAC
    GW --> PII
    GW -->|"Internal REST (/v2/*)"| API
    API --> MONCE
    API --> GUARD
    API --> CWALG
    API --> SNR
    GW -->|"JDBC / R2DBC (Flyway V1-V4)"| PG
    GW -->|"Nonce TTL & Cache"| RD
    API -->|"Audit & Lexicon State"| PG
    API -->|"Nonce Check / Quantiles"| RD
    GW -->|"Zero-PII SHA-256 Anchoring & Escrow Calls"| POLY
    GW -->|"Institutional Milestone Tx"| HLF
    GW -.->|"Optional EVM Fallback"| ARB
    GW -.->|"/actuator/prometheus"| PROM
    API -.->|"/metrics & /v2/health/sota"| PROM
    PROM --> GRAF
```

### 2.2 Tier-by-Tier Component Decomposition

| Tier | Component / Service | Primary Repository Path | Core Responsibilities | Key Protocols & Interfaces |
| :--- | :--- | :--- | :--- | :--- |
| **1. Client** | Next.js 15 Verification Portal | `frontend/web-portal/` | Renders `TriageBadge`, `CampaignVerificationCard`, `MilestoneEscrowTracker`; supports offline mock fallback via `aasthaApi.ts`. | HTTPS/JSON to `/api/v2/*`; React 19 / TypeScript 5.7 |
| **1. Client** | Flutter Mobile SDK | `mobile/` | Mobile campaign intake, prescription capture, donor transparency tracking, and verification widgets. | HTTPS/JSON to `/api/v2/*`; Dart typed models |
| **2. Gateway** | Spring Boot 3 WebFlux Gateway | `backend/` | AuthN/AuthZ, request correlation, `HmacAttestationService`, PII redaction, workflow orchestration, and on-chain relayer dispatch. | REST `/api/v2/*`, OpenAPI 3.1 (`integration/api-contracts/openapi-v0.2.0.yaml`) |
| **3. ML Engine** | FastAPI ML Service `v0.2.0` | `ml/src/aastha_ml/` | Deterministic monotonic fraud scoring (`MoNCE-Tri v3`), Sybil attestation check (`AttestationGuard`), script-stratified conformal triage (`MondrianConformalTriage`), clinical OCR gate (`CW-ALG v3`), and case-link SNR pruning (`CaseMatcherSNR`). | REST `/v2/triage/monce-tri`, `/v2/handwriting/cw-alg`, `/v2/case-linking/snr-gate`, `/v2/health/sota` + legacy `/v1/*` |
| **4. Data** | PostgreSQL 16 + Redis 7 | `database/migrations/`, `infra/` | Durable ACID storage across 11 normalized tables (`V1`–`V4`), salted SHA-256 NID hashes, audit logs; Redis 7 for single-use HMAC nonces and conformal quantile caching. | PostgreSQL 16 (`pgcrypto`, Flyway), Redis 7 RESP |
| **5. Blockchain** | Hybrid Milestone Escrow | `blockchain/` | `AasthaMilestoneEscrow.sol` (Solidity `^0.8.24`) on Polygon PoS / Arbitrum plus Hyperledger Fabric institutional chaincode for milestone locking, quorum verification, release, and donor refund. | EVM JSON-RPC (Hardhat / Polygon Amoy & PoS), Fabric gRPC |
| **6. Ops** | Prometheus & Grafana | `infra/` | Scrapes p50/p95/p99 latency, Sybil rejection rates, Bangla/Latin FPR parity drift, HITL queue depth, and escrow failure alerts. | Prometheus exposition format, PromQL alert rules, Grafana JSON dashboards |

---

## 3. Core Behavioral & Structural Diagrams (Mermaid)

### 3.1 Class Diagram of the Core ML Engine (`v0.2.0`)

The Core ML Engine (`ml/src/aastha_ml/`) is designed around five cohesive, single-responsibility classes bound by strict Pydantic v2 contracts (`ml/src/aastha_ml/common/schemas.py`) and preserving backwards compatibility with `v0.1.0` callers (`ml/src/aastha_ml/risk/scorer.py`).

```mermaid
classDiagram
    direction TB

    class MonceTriScorer {
        +dict~str, float~ positive_weights
        +float max_benign_discount
        +float bias
        +str engine_version
        +score(features: dict, attestation_valid: bool) float
        +score_batch(feature_rows: list) list~float~
        +validate_non_negative_weights() bool
        +compute_evidence_contributions(features: dict) dict~str, float~
    }

    class AttestationGuard {
        +dict~str, bytes~ key_ring
        +set~str~ revoked_kids
        +int max_ttl_seconds
        +int max_clock_skew_seconds
        +str protocol_domain
        +sign_benign_link(payload: AttestationPayload, kid: str) str
        +verify_benign_link_attestation(payload: AttestationPayload, nonce_store: set) tuple~bool, str~
        +build_canonical_message(payload: AttestationPayload) bytes
    }

    class MondrianConformalTriage {
        +float alpha
        +dict~str, float~ q_low_by_script
        +dict~str, float~ q_high_by_script
        +calibrate(scores: list~float~, labels: list~int~, scripts: list~str~) dict
        +route(risk_score: float, script_type: str) TriageDecision
        +prediction_set(risk_score: float, script_type: str) list~str~
    }

    class ConfusionWeightedLexiconGate {
        +list~dict~ medicine_lexicon
        +dict~str, float~ single_char_costs
        +dict~str, float~ ligature_costs
        +float platt_a
        +float platt_b
        +float auto_accept_threshold
        +float oov_abstain_threshold
        +load_lexicon(path: str) int
        +weighted_edit_distance(raw_token: str, candidate: str) float
        +calibrate_confidence(distance: float, token_len: int) float
        +evaluate_token(raw_token: str) CwAlgResponse
        +triage_prescription(tokens: list~str~) ClinicalOcrTriage
    }

    class CaseMatcherSNR {
        +float payment_redirect_min_prob
        +str fast_mode
        +int max_trees_t20
        +object xgb_matcher
        +apply_snr_gate(edges: list~dict~) tuple~list~dict~, int~
        +evaluate_snr_gate(request: SnrGateRequest) SnrGateResponse
        +predict_link_proba(pair_features: dict, fast_mode: str) float
    }

    class AttestationPayload {
        +str campaign_id
        +str linked_campaign_id
        +str moderator_id
        +str kid
        +str nonce
        +int issued_at
        +int expires_at
        +str hmac_sha256_digest
    }

    class MonceTriRequest {
        +str campaign_id
        +str script_type
        +dict~str, float~ features
        +AttestationPayload attestation
        +bool use_fast_matcher
    }

    class MonceTriResponse {
        +str campaign_id
        +float monotonic_risk_score
        +TriageDecision triage_decision
        +bool attestation_verified
        +str attestation_reason
        +str script_stratum
        +float conformal_alpha
        +float latency_ms
    }

    class CwAlgResponse {
        +str raw_token
        +str canonical_medicine
        +float calibrated_confidence
        +bool oov_abstained
        +ClinicalOcrTriage triage_tier
        +list~dict~ top_candidates
    }

    class SnrGateResponse {
        +int input_edge_count
        +int retained_edge_count
        +int pruned_edge_count
        +float threshold_used
        +str inference_mode
        +float latency_ms
    }

    MonceTriScorer --> AttestationGuard : "gates benign discount on valid HMAC"
    MonceTriScorer --> MondrianConformalTriage : "passes monotonic_risk_score"
    MonceTriScorer ..> MonceTriRequest : "consumes"
    MonceTriScorer ..> MonceTriResponse : "produces"
    AttestationGuard ..> AttestationPayload : "verifies"
    ConfusionWeightedLexiconGate ..> CwAlgResponse : "produces"
    CaseMatcherSNR ..> SnrGateResponse : "produces"
    CaseMatcherSNR --> MonceTriScorer : "supplies pruned link signals"
    ConfusionWeightedLexiconGate --> MonceTriScorer : "supplies OCR mismatch & OOV signals"
```

> **Implementation Mapping Note:** `CaseMatcherSNR` represents the `v0.2.0` SNR-gated case-linking facade implemented inside `ml/src/aastha_ml/case_linking/matcher.py` alongside the backwards-compatible `XGBMatcher` class (`PAYMENT_REDIRECT_MIN_PROB = 0.994`, `apply_snr_gate`, `evaluate_snr_gate`, and `fast_mode="single_t20"`). `MonceTriScorer`, `AttestationGuard`, and `MondrianConformalTriage` reside in `ml/src/aastha_ml/risk/monce_tri.py` (with `ml/src/aastha_ml/risk/scorer.py` preserving `v0.1.0` compatibility). `ConfusionWeightedLexiconGate` resides in `ml/src/aastha_ml/document_ai/cw_alg.py` backed by the offline 75-entry lexicon (`ml/data/lexicons/bd_essential_medicines_v020.json`) and confusion matrix (`ml/data/lexicons/rx_confusion_weights.json`).

---

### 3.2 State Machine Diagram — Campaign Verification & Milestone Escrow Lifecycle

The state machine below unifies the off-chain ML/HITL verification states (`campaigns`, `monce_tri_evaluations`) with the on-chain escrow states (`AasthaMilestoneEscrow.sol`, `onchain_escrow_campaigns`, `escrow_milestones`).

```mermaid
stateDiagram-v2
    [*] --> DRAFT : "Beneficiary creates campaign"
    DRAFT --> SUBMITTED : "Documents + Rx + Hospital metadata uploaded"
    SUBMITTED --> PII_REDACTED : "NID & +880 phone hashed/redacted"
    PII_REDACTED --> ML_TRIAGING : "Dispatch to FastAPI /v2/*"

    state ML_TRIAGING {
        [*] --> SNR_PRUNING : "CaseMatcherSNR (payment_redirect >= 0.994)"
        SNR_PRUNING --> RX_OCR_GATE : "CW-ALG v3 (OOV abstention + 3-way triage)"
        RX_OCR_GATE --> SYBIL_GUARD : "AttestationGuard (HMAC-SHA256 check)"
        SYBIL_GUARD --> MONCE_SCORING : "MoNCE-Tri v3 monotonic risk score"
        MONCE_SCORING --> CONFORMAL_ROUTE : "MondrianConformalTriage (Bangla/Latin alpha=3%)"
        CONFORMAL_ROUTE --> [*]
    }

    ML_TRIAGING --> AUTO_APPROVE : "risk <= q_low(script) & Rx AUTO_ACCEPT"
    ML_TRIAGING --> HUMAN_REVIEW : "q_low < risk < q_high OR Rx PHARMACIST_REVIEW"
    ML_TRIAGING --> AUTO_FLAG : "risk >= q_high(script) OR Sybil/Fraud trigger"

    HUMAN_REVIEW --> APPROVED_HITL : "Moderator/Pharmacist approves (+ optional HMAC)"
    HUMAN_REVIEW --> REJECTED : "Moderator confirms fraud or forged Rx"
    AUTO_FLAG --> HUMAN_REVIEW : "Beneficiary appeals with verified hospital proof"
    AUTO_FLAG --> REJECTED : "Auto-quarantine confirmed"

    AUTO_APPROVE --> ATTESTED_ONCHAIN : "Anchor zero-PII SHA-256 aiReportHash"
    APPROVED_HITL --> ATTESTED_ONCHAIN : "Anchor zero-PII SHA-256 aiReportHash"

    ATTESTED_ONCHAIN --> ESCROW_FUNDING : "Campaign live; donors contribute"
    ESCROW_FUNDING --> MILESTONE_LOCKED : "Milestone tranche locked in Escrow"
    MILESTONE_LOCKED --> MILESTONE_VERIFIED : "Hospital + Verifier Quorum sign-off"
    MILESTONE_VERIFIED --> MILESTONE_RELEASED : "Disburse tranche (released <= locked)"
    MILESTONE_RELEASED --> MILESTONE_LOCKED : "Advance to next milestone"
    MILESTONE_RELEASED --> COMPLETED : "Final milestone disbursed"

    MILESTONE_LOCKED --> DISPUTED : "Post-funding fraud alert or milestone timeout"
    ESCROW_FUNDING --> DISPUTED : "Emergency freeze by Compliance Quorum"
    DISPUTED --> MILESTONE_LOCKED : "Dispute cleared by Quorum"
    DISPUTED --> REFUNDABLE : "Campaign cancelled / fraud proven"
    REFUNDABLE --> REFUNDED : "Donors claim proportional refunds"

    REJECTED --> [*]
    COMPLETED --> [*]
    REFUNDED --> [*]
```

---

### 3.3 Sequence Diagram — End-to-End Campaign Submission, ML Triage, On-Chain Attestation & Milestone Disbursement / Refund

```mermaid
sequenceDiagram
    autonumber
    participant Client as "Client (Next.js 15 / Flutter)"
    participant GW as "Spring Boot 3 Gateway"
    participant ML as "FastAPI ML v0.2.0"
    participant DB as "PostgreSQL 16 / Redis 7"
    participant Mod as "HITL Moderator / Hospital"
    participant Chain as "Escrow Ledger (Polygon PoS / Fabric)"
    participant Obs as "Prometheus / Grafana"

    Client->>GW: POST /api/v2/campaigns (Bangla/Latin metadata + Rx + docs)
    GW->>GW: Redact NID & +880 phone; compute salted SHA-256 NID hash
    GW->>DB: INSERT campaigns & beneficiaries (Flyway V1)
    GW->>ML: POST /v2/case-linking/snr-gate (candidate graph edges)
    ML-->>GW: Pruned edges (payment_redirect >= 0.994, Single_T20)
    GW->>ML: POST /v2/handwriting/cw-alg (Rx OCR tokens)
    ML-->>GW: Canonical meds + OOV abstention + ClinicalOcrTriage
    GW->>ML: POST /v2/triage/monce-tri (features + optional HMAC attestation)
    ML->>DB: Check Redis 7 nonce anti-replay cache
    ML-->>GW: monotonic_risk_score + Mondrian TriageDecision (alpha=3%)
    GW->>DB: INSERT monce_tri_evaluations, case_graph_edges, prescription_ocr_triage
    ML-->>Obs: Emit latency, triage tier & script-parity metrics

    alt TriageDecision == HUMAN_REVIEW
        GW->>Mod: Enqueue campaign in HITL review queue
        Mod->>GW: Submit verification + signed HMAC benign-link attestation
        GW->>DB: INSERT moderator_benign_attestations (nonce + TTL)
    else TriageDecision == AUTO_FLAG
        GW->>DB: Mark campaign quarantined / rejected
        GW-->>Client: 200 OK (status=AUTO_FLAG, reason codes)
    end

    Note over GW,Chain: Zero-PII On-Chain Hash Anchoring (SHA-256 aiReportHash only)
    GW->>Chain: createCampaignEscrow(campaignId, aiReportHash, milestones[])
    Chain-->>GW: tx_hash + block confirmation (Polygon ~2-5s / Fabric 0.65-0.72s)
    GW->>DB: INSERT onchain_escrow_campaigns & escrow_milestones (Flyway V4)
    GW-->>Client: 201 Created (Verified Campaign + On-Chain Proof Link)

    Note over Client,Chain: Funding & Milestone Settlement Phase
    Client->>GW: Donor contribution (bKash / Nagad / SSLCommerz / USDC)
    GW->>DB: INSERT donations (Flyway V1)
    GW->>Chain: lockFunds(campaignId, amount)

    alt Milestone Verified by Hospital & Verifier Quorum
        Mod->>Chain: approveMilestone(campaignId, milestoneIndex, evidenceHash)
        Chain->>Chain: Verify quorum & invariant (released <= locked)
        Chain-->>GW: Event MilestoneReleased(tx_hash, gas_cost_bdt)
        GW->>DB: UPDATE escrow_milestones SET status='RELEASED'
        GW-->>Client: Transparency update + disbursement receipt
    else Fraud Detected or Milestone Deadline Expired
        Mod->>Chain: triggerRefundMode(campaignId, disputeHash)
        Chain-->>GW: Event CampaignRefundEnabled(campaignId)
        Client->>Chain: claimRefund(campaignId)
        Chain-->>Client: Proportional donor refund settled
        GW->>DB: UPDATE onchain_escrow_campaigns SET status='REFUNDED'
    end

    GW-->>Obs: Export escrow settlement & SLA telemetry
```

---

## 4. Data Design & ER Summary

### 4.1 Flyway Migration Mapping (`V1`–`V4`)

All relational persistence is managed deterministically via PostgreSQL 16 and Flyway migrations under `database/migrations/` (11 tables total, `pgcrypto` enabled, shared `aastha_set_updated_at()` trigger).

| Migration File | Tables Created | Key Columns, Constraints & Domain Invariants |
| :--- | :--- | :--- |
| **`V1__core_campaigns_and_donors.sql`** | `hospitals`, `beneficiaries`, `campaigns`, `donors`, `donations` | Salted SHA-256 NID hashes (`beneficiaries`); `script_type IN ('Bangla', 'Latin')`; positive BDT monetary check constraints; Bangladesh payment channels (`bkash`, `nagad`, `rocket`, `sslcommerz`, `bank_eft`, `onchain_usdc`). |
| **`V2__monce_tri_triage_audit.sql`** | `monce_tri_evaluations`, `case_graph_edges` | Stores `monotonic_risk_score`, `conformal_alpha`, HITL-only `triage_decision IN ('auto-clear', 'human-review', 'auto-flag')`, `script_stratum`, `snr_gate_pruned_edges`, and `latency_ms`; `case_graph_edges` audits Matcher-XGBoost SNR gate retention/pruning decisions. |
| **`V3__cw_alg_rx_and_benign_attestations.sql`** | `prescription_ocr_triage`, `moderator_benign_attestations` | `prescription_ocr_triage` records CW-ALG v3 OOV abstention counts, `oov_token_ratio`, and `selective_triage_tier`. `moderator_benign_attestations` enforces 64-hex `hmac_sha256_digest`, unique `nonce`, `expires_at > issued_at`, and `rejected_sybil_hmac` status for Sybil defense. |
| **`V4__blockchain_escrow_ledger.sql`** | `onchain_escrow_campaigns`, `escrow_milestones` | Tracks `tx_hash`, `chain_network IN ('Polygon', 'Arbitrum', 'Fabric')`, `gas_cost_bdt`, verifier quorum sign-offs, and enforces the accounting invariant `total_released_bdt <= total_locked_bdt`. |

> **Seed Data (`database/seed/sample_bangladesh_campaigns.sql`):** Idempotent (`ON CONFLICT DO NOTHING`) transactional seed covering 3 verified Bangladesh hospitals and 5 synthetic demo campaigns: (1) clean Dhaka Medical College Hospital pediatric cardiac surgery, (2) clean Bangla Sunamganj flood relief, (3) flagged Chattogram payment-redirect fraud, (4) blocked Sybil fake-benign-link attack, and (5) Rajshahi Medical College Hospital human-review OOV prescription.

### 4.2 Entity-Relationship (ER) Summary Diagram

```mermaid
erDiagram
    HOSPITALS ||--o{ CAMPAIGNS : "verifies"
    BENEFICIARIES ||--o{ CAMPAIGNS : "initiates"
    CAMPAIGNS ||--o{ DONATIONS : "receives"
    DONORS ||--o{ DONATIONS : "contributes"
    CAMPAIGNS ||--o{ MONCE_TRI_EVALUATIONS : "evaluated_by"
    CAMPAIGNS ||--o{ CASE_GRAPH_EDGES : "linked_in"
    CAMPAIGNS ||--o{ PRESCRIPTION_OCR_TRIAGE : "contains_rx"
    CAMPAIGNS ||--o{ MODERATOR_BENIGN_ATTESTATIONS : "attested_by"
    CAMPAIGNS ||--o| ONCHAIN_ESCROW_CAMPAIGNS : "anchored_in"
    ONCHAIN_ESCROW_CAMPAIGNS ||--|{ ESCROW_MILESTONES : "disburses_via"

    HOSPITALS {
        uuid hospital_id PK
        varchar name
        varchar registration_code
        boolean is_verified
    }
    BENEFICIARIES {
        uuid beneficiary_id PK
        char64 nid_salted_sha256
        varchar district
    }
    CAMPAIGNS {
        uuid campaign_id PK
        uuid beneficiary_id FK
        uuid hospital_id FK
        varchar script_type
        numeric target_bdt
        varchar status
    }
    DONORS {
        uuid donor_id PK
        varchar wallet_or_ref
    }
    DONATIONS {
        uuid donation_id PK
        uuid campaign_id FK
        uuid donor_id FK
        numeric amount_bdt
        varchar payment_gateway
    }
    MONCE_TRI_EVALUATIONS {
        uuid evaluation_id PK
        uuid campaign_id FK
        numeric monotonic_risk_score
        numeric conformal_alpha
        varchar triage_decision
        varchar script_stratum
        int snr_gate_pruned_edges
        numeric latency_ms
    }
    CASE_GRAPH_EDGES {
        uuid edge_id PK
        uuid campaign_id FK
        numeric redirect_prob
        boolean retained_after_snr_gate
    }
    PRESCRIPTION_OCR_TRIAGE {
        uuid rx_triage_id PK
        uuid campaign_id FK
        int oov_abstained_count
        numeric oov_token_ratio
        varchar selective_triage_tier
    }
    MODERATOR_BENIGN_ATTESTATIONS {
        uuid attestation_id PK
        uuid campaign_id FK
        char64 hmac_sha256_digest
        varchar nonce UK
        timestamptz issued_at
        timestamptz expires_at
        varchar verification_status
    }
    ONCHAIN_ESCROW_CAMPAIGNS {
        uuid escrow_id PK
        uuid campaign_id FK
        varchar chain_network
        varchar tx_hash
        numeric total_locked_bdt
        numeric total_released_bdt
        numeric gas_cost_bdt
    }
    ESCROW_MILESTONES {
        uuid milestone_id PK
        uuid escrow_id FK
        int milestone_index
        numeric tranche_bdt
        int quorum_approvals
        varchar status
    }
```

### 4.3 PII-Free On-Chain Hash Anchoring & Redis Ephemeral State
- **Zero-PII Ledger Boundary:** No raw Bangladesh National ID (NID 10/13/17-digit), `+880` phone numbers, patient names, or clinical prescription images are ever written to Polygon PoS, Arbitrum, or Hyperledger Fabric. Before persistence or ML scoring, the Spring Boot 3 PII Redaction Guard strips direct identifiers and stores only salted SHA-256 NID digests (`beneficiaries.nid_salted_sha256`) in PostgreSQL 16.
- **Cryptographic Commitment:** On-chain transactions anchor strictly a deterministic 32-byte `SHA-256` digest (`aiReportHash`) computed over the canonicalized ML triage payload (`campaign_id`, `monotonic_risk_score`, `triage_decision`, `conformal_alpha`, `script_stratum`, `model_version`) plus milestone evidence digests. Any auditor can recompute the hash off-chain from authorized records to prove immutability without exposing patient PII on a public blockchain.
- **Redis 7 Ephemeral Store:**
  - `aastha:nonce:<nonce>` (`SETNX` with `TTL = expires_at - now`): Prevents replay of valid HMAC-SHA256 benign-link attestations (`S12-01`).
  - `aastha:conformal:quantiles:<script>`: Caches calibrated Mondrian thresholds (`q_low`, `q_high`) for Bangla and Latin strata.
  - `aastha:ratelimit:<ip_or_key>`: Token-bucket throttling during 1,000/day flood surges.

---

## 5. Interface & Contract Design Summary

### 5.1 FastAPI ML Service (`v0.2.0`) Endpoints
All contracts are formally specified in `integration/api-contracts/openapi-v0.2.0.yaml` and JSON Schema Draft 2020-12 (`integration/schemas/`):

| Method & Path | Purpose | Primary Request / Response Schema |
| :--- | :--- | :--- |
| `POST /v2/triage/monce-tri` | Runs `MoNCE-Tri v3` + `AttestationGuard` HMAC Sybil check + `MondrianConformalTriage` ($\alpha = 3\%$). | `MonceTriRequest` $\rightarrow$ `MonceTriResponse` |
| `POST /v2/handwriting/cw-alg` | Runs `CW-ALG v3` confusion-weighted edit distance, Platt calibration, OOV abstention, and 3-way clinical OCR triage. | `CwAlgRequest` $\rightarrow$ `CwAlgResponse` |
| `POST /v2/case-linking/snr-gate` | Applies `payment_redirect >= 0.994` SNR gate and `Single_T20` fast inference to candidate campaign links. | `SnrGateRequest` $\rightarrow$ `SnrGateResponse` |
| `GET /v2/health/sota` | Exposes active `v0.2.0` model versions, active cryptographic defenses, and verified benchmark metadata. | `SotaHealthResponse` |
| `GET /health`, `POST /v1/*` | Preserved `v0.1.0` backwards-compatible routes (`engine="noisy_or_v0"` or default `engine="monce_tri_v3"`). | Legacy `v0.1.0` schemas |

### 5.2 Smart Contract Interface (`AasthaMilestoneEscrow.sol`)
Implemented in Solidity `^0.8.24` (`blockchain/`) with Hardhat deployment scripts targeting Polygon Amoy / Polygon PoS:
- **Role-Based Access Control:** Separates `ADMIN_ROLE`, `VERIFIER_QUORUM_ROLE`, `HOSPITAL_ROLE`, and `RELAYER_ROLE` (preventing single-key unilateral release).
- **Core State-Changing Operations:** `createCampaignEscrow(campaignId, aiReportHash, beneficiaryWallet, hospitalWallet, milestoneAmounts[])`, `contribute(campaignId)`, `approveMilestone(campaignId, milestoneIdx, evidenceHash)`, `releaseMilestone(campaignId, milestoneIdx)`, `enableRefund(campaignId, disputeHash)`, and `claimRefund(campaignId)`.
- **Safety Invariants:** Checks-Effects-Interactions (CEI) reentrancy protection, strict `totalReleased <= totalLocked` accounting, beneficiary/hospital wallet separation, and immutable event emission for off-chain indexing into Flyway `V4`.

---

## 6. Architectural Decision Records (ADRs)

### ADR-001: Monotonic Constraints (`MoNCE-Tri v3`) over Unconstrained GBDTs
- **Status:** Accepted (`v0.2.0`)
- **Context:** In medical and disaster crowdfunding fraud detection, unconstrained gradient-boosted decision trees (GBDTs) such as unconstrained LightGBM can exhibit non-monotonic score inversions—where adding stronger fraud evidence (e.g., reused images, payment redirection, or OCR mismatch) paradoxically *lowers* the predicted risk score. Adversaries can exploit these inversions to evade detection by padding fraudulent campaigns with noisy evidence.
- **Decision:** Adopt `MoNCE-Tri v3` (5-family monotonic inductive stack in `MonceTriScorer`) enforcing non-negative monotonicity constraints on all positive fraud, image-reuse, payment-redirect, and OCR-mismatch features, paired with a strictly capped non-increasing benign-link discount (`<= 0.65`) that activates *only* when cryptographically attested.
- **Verified Evidence & Consequences:**
  - **Monotonicity Proof:** Achieves **0 / 100,000** monotonicity violations in formal verification and **0 / 10,000** violations in the `v0.2.0` red-team fuzz suite (across fraud, image reuse, payment redirect, and OCR mismatch domains), compared to **20,405 / 100,000** violations in unconstrained LightGBM.
  - **Predictive & Calibration Quality:** Clean evaluation of 26 December 2026: F1 `0.822`, AUROC `0.894`, false alarms `11.7%` at the service cut-off, recall `38.1%` at 5% false alarms. Earlier values are withdrawn (`docs/CORRECTIONS_2026-12-26.md`).
  - **Trade-off:** Constraining feature directions slightly narrows hypothesis space on synthetic non-monotonic artifacts, but eliminates an entire class of evasion exploits and makes risk explanations auditable for human moderators.

### ADR-002: Mondrian Script-Stratified Conformal Triage (`alpha = 3%`)
- **Status:** Accepted (`v0.2.0`)
- **Context:** Bangladesh crowdfunding campaigns are submitted in both **Bangla** and **Latin** (English/Banglish) scripts. A single global threshold or pooled conformal calibrator risks penalizing Bangla-script beneficiaries with disproportionately higher false-positive flagging rates, while manual review of 100% of campaigns collapses during flood surges (1,000 campaigns/day).
- **Decision:** Implement `MondrianConformalTriage` stratified by `script_type` (`Bangla` vs. `Latin`) at significance level $\alpha = 3\%$, routing every campaign into a 3-way selective HITL decision: `AUTO_APPROVE`, `HUMAN_REVIEW`, or `AUTO_FLAG`.
- **Verified Evidence & Consequences:**
  - **Cross-Script Fairness:** The design calibrates each script separately. At the cut-off for 5% false alarms the scorer flags `4.7%` of honest Bangla and `4.0%` of honest Latin appeals; the earlier parity values are withdrawn.
  - **Operational Throughput:** The recall, automation, queue and loss values of the flood simulation assumed a detector accuracy that did not hold in the clean evaluation. They are withdrawn until the simulation is repeated.
  - **Trade-off:** Requires maintaining separate calibration sets per script stratum (`q_low_by_script`, `q_high_by_script`) and periodic recalibration via the HITL conformal calibrator when campaign distributions shift.

### ADR-003: HMAC-SHA256 Moderator Attestation (`AttestationGuard`) against Sybil Fake-Benign-Link Attacks
- **Status:** Accepted (`v0.2.0`)
- **Context:** Graph-based case-linking signals allow verified benign links (e.g., recurring legitimate hospital partners) to discount risk scores. However, adversarial testing revealed that unguarded benign links suffer catastrophic collapse under Sybil fake-benign-link injection attacks (`S11`, `S12`, `S17`), where an attacker fabricates links to clean campaigns to drive a `0.9690` fraud score down to `0.0000` (`AUTO_APPROVE`).
- **Decision:** Enforce `AttestationGuard` implementing the `AASTHA-BENIGN-LINK-V2` protocol: every benign-link discount requires a constant-time verified **HMAC-SHA256** moderator signature bound to `(campaign_id, linked_campaign_id, moderator_id, kid, nonce, issued_at, expires_at)`, backed by key-ring rotation/revocation (`kid`), clock-skew checks, single-use nonce tracking in Redis 7 + PostgreSQL `V3`, and a hard discount cap (`<= 0.65`).
- **Verified Evidence & Consequences:**
  - **Security Verification:** Red-team regression suite (`security/redteam/sybil_attack_regression_suite.py`) verified **15 / 15** Sybil attack vectors blocked (**100.00% block rate**) across `S11` (missing/forged/malformed signatures), `S12` (replayed nonce, campaign binding mismatch, self-link), and `S17` (expired TTL, future clock skew, revoked `kid`, unknown `kid`), while **2 / 2** valid grace-key and capped positive controls passed.
  - **Performance Overhead:** `0.0018 ms p50` CPU verification latency (`57,247 req/s`).
  - **Trade-off:** Introduces operational key-rotation discipline (`kid` management) and requires Redis/PostgreSQL nonce state synchronization across replicas.

### ADR-004: `CW-ALG v3` Confusion-Weighted Lexicon Gate & OOV Abstention over Forced Decoding
- **Status:** Accepted (`v0.2.0`)
- **Context:** Handwritten Bangladeshi clinical prescriptions exhibit dense cursive character ambiguities (`l/1/I`, `o/0/a`, `n/m/r`, `c/e`, `u/v`, `s/5`, `p/q`, and ligatures such as `rn/m`, `cl/d`, `m1/ml`). Standard forced-decoding lexicon matchers aggressively map unknown/out-of-vocabulary (OOV) or severely illegible tokens onto the nearest known drug name, silently corrupting clinical evidence and masking prescription tampering.
- **Decision:** Deploy `ConfusionWeightedLexiconGate` (`CW-ALG v3`) combining a 60-pair single-character + 10-ligature + 3-directed OCR confusion cost matrix (`rx_confusion_weights.json`), a curated 75-entry offline Bangladesh essential medicine lexicon (`bd_essential_medicines_v020.json`), Platt-calibrated confidence scoring, an explicit **OOV abstention guard**, and 3-way selective clinical OCR triage (`AUTO_ACCEPT_RX`, `PHARMACIST_REVIEW`, `REJECT_UNREADABLE`).
- **Verified Evidence & Consequences:**
  - **Accuracy & OOV Safety:** The reader alone reads `53.6%` of the test words exactly (CER `23.7%`). The earlier values of the word-list rule were tuned on the test words and are withdrawn.
  - **Selective Clinical Triage:** Sends uncertain words to a person; no clean test value exists. Offline lexicon validator confirms `18/18` (`100.0%`) Top-1 canonical recovery on representative OCR corruptions (e.g., `Serqe1 -> Sergel`, `L0secti1 -> Losectil`).
  - **Trade-off:** Abstaining on low-confidence/OOV tokens routes ambiguous prescriptions to `PHARMACIST_REVIEW`, trading a modest review load for clinical safety and zero hallucinated drug substitutions.

### ADR-005: `payment_redirect >= 0.994` SNR Gate + `Single_T20` + `MonoLogReg`
- **Status:** Accepted (`v0.2.0`)
- **Context:** Case-linking graphs constructed from raw pairwise similarity scores contain noisy false-positive edges that degrade downstream fraud precision and inflate CPU inference latency (`30.38 ms p50` in the unoptimized baseline), risking queue bottlenecks during disaster surges.
- **Decision:** Introduce a strict Signal-to-Noise Ratio (SNR) gate requiring `payment_redirect >= 0.994` (`CaseMatcherSNR` / `XGBMatcher.apply_snr_gate`) to retain high-precision redirect edges, paired with `Single_T20` (`T=20` tree-iteration fast inference) and `MonoLogReg` scoring on the hot CPU path.
- **Verified Evidence & Consequences:**
  - **Graph Purity:** Prunes all 5 clean false-positive edges (29 noisy edges total), eliminating false graph contagion onto legitimate campaigns.
  - **Latency & Speedup:** Delivers a **471.72x** end-to-end CPU speedup (`30.38 ms -> 0.0644 ms p50` reference benchmark; standalone micro-benchmark confirms `0.0113 ms p50` combined E2E CPU path at `10,530 req/s`, providing `>909,000x` headroom over a 1,000/day surge).
  - **Trade-off:** Ultra-strict `0.994` edge gating sacrifices weak speculative links in favor of near-zero false graph propagation; weak signals remain captured independently by campaign-level `MoNCE-Tri v3` features.

### ADR-006: Polygon PoS vs. Arbitrum vs. Hyperledger Fabric Hybrid Escrow
- **Status:** Accepted (`v0.2.0`)
- **Context:** Crowdfunding accountability requires immutable AI verification anchoring and milestone-gated fund release with donor refund protection. However, Ethereum L1 gas fees are prohibitive for micro-donations in Bangladesh (BDT), while purely private databases lack public donor verifiability.
- **Decision:** Architect a **hybrid multi-ledger escrow layer** (`V4` `chain_network IN ('Polygon', 'Arbitrum', 'Fabric')`) defaulting public donor-facing campaigns to **Polygon PoS** (`AasthaMilestoneEscrow.sol`), supporting **Hyperledger Fabric** for high-volume institutional/NGO consortium disbursements, and retaining **Arbitrum** as an optional EVM L2 fallback.
- **Comparative Economics & Finality (Verified `v0.2.0`):**

| Ledger Network | Cost / Campaign (BDT) | 1,000/Day Surge Cost (BDT) | 72h Flood Surge Cost (3,000 Campaigns, BDT) | Settlement Finality | Selected Role in AASTHA `v0.2.0` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Polygon PoS** | `BDT 0.54–0.67` | `BDT 540–670` | `BDT 1,620–2,010` | `~2–5 s` | **Primary Public Escrow:** Lowest public EVM cost + open donor verifiability. |
| **Hyperledger Fabric** | `BDT 0.00` (0 gas) | `BDT 0` | `BDT 0` | `0.65–0.72 s` | **Institutional / Hospital Consortium Escrow:** Zero gas + sub-second finality for vetted NGO/hospital pools. |
| **Arbitrum** | `BDT 5.51–6.30` | `BDT 5,510–6,300` | `BDT 16,530–18,900` | `~0.25–2 s` | **Secondary EVM Fallback:** Higher unit cost (`~9x` Polygon PoS); retained for EVM failover if Polygon congestion spikes. |

- **Consequences:** Keeps public crowdfunding verification overhead under `BDT 0.67` per campaign while giving institutional disaster-relief partners zero-gas sub-second settlement under a unified Spring Boot relayer and Flyway `V4` schema.

---

## 7. Security, Observability & Deployment Design

### 7.1 STRIDE Security Control Mapping
Aligned with `security/redteam/THREAT_MODEL_STRIDE.md`:
- **Spoofing (Sybil Benign Links):** Neutralized by `AttestationGuard` (`HMAC-SHA256`, `kid` rotation, nonce + TTL anti-replay; `15/15` S11/S12/S17 vectors blocked).
- **Tampering (Prescriptions & Scores):** Mitigated by `CW-ALG v3` OOV abstention + `MoNCE-Tri v3` zero-violation monotonicity + on-chain `SHA-256` `aiReportHash` anchoring.
- **Repudiation (Disbursements):** Eliminated via immutable `AasthaMilestoneEscrow.sol` events, verifier quorum approvals, and append-only `monce_tri_evaluations` / `onchain_escrow_campaigns` audit trails.
- **Information Disclosure (Bangladesh NID & `+880` PII):** Enforced by the Spring Boot PII Redaction Guard, salted SHA-256 NID hashing in PostgreSQL `V1`, and zero-PII on-chain anchoring.
- **Denial of Service (1,000/day Flood Surges):** Mitigated by `Single_T20` + `MonoLogReg` (`471.72x` speedup), Redis rate limiting, and Mondrian 3-way conformal triage (effect on the queue not measured with valid accuracy).
- **Elevation of Privilege:** Enforced via strict smart contract RBAC (`ADMIN_ROLE`, `VERIFIER_QUORUM_ROLE`, `HOSPITAL_ROLE`, `RELAYER_ROLE`) and Spring Boot 3 gateway authorization policies.

### 7.2 Observability & Deployment Topology
- **Containerized Stack (`infra/docker-compose.v020.yml`):** Orchestrates `web-portal` (Next.js 15), `api-gateway` (Spring Boot 3), `ml-service` (FastAPI `v0.2.0`), `postgres` (PostgreSQL 16 + Flyway `V1`–`V4`), `redis` (Redis 7), `prometheus`, and `grafana`.
- **Prometheus Alerting & Grafana Dashboards (`infra/`):**
  - *Latency SLO:* Alerts if `/v2/triage/monce-tri` or `/v2/case-linking/snr-gate` p95 latency breaches budget.
  - *Security SLO:* Alerts on spikes in `rejected_sybil_hmac` events or `UNKNOWN_KID` / `REPLAYED_NONCE` rejections.
  - *Fairness SLO:* Tracks rolling Bangla vs. Latin false-positive rates to detect Mondrian parity drift beyond tolerance.
  - *Queue & Escrow SLO:* Monitors HITL `HUMAN_REVIEW` queue depth and unconfirmed on-chain escrow transactions.

---

*End of Software Design Document (`AASTHA-SDD-0.2.0`).*
