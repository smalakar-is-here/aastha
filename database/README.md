# Project AASTHA `v0.2.0` — PostgreSQL Schema, Flyway Migrations & Seed Data

> **Prototype of 0.2.0.** The team's backend creates its own tables, and the ML service has its own database ([the guide](../integration/ML_INTEGRATION_GUIDE.md)). Neither uses these files.

**Team:** UIU CSE Software Engineering Lab — Group 7 (Team Anirban)  
**Target Engine:** PostgreSQL 15+ (with `pgcrypto`)  
**Migration Tool:** Flyway CLI 10+  
**Release Date:** 2026-12-14

This directory contains the versioned PostgreSQL schema migrations and idempotent Bangladesh-realistic synthetic seed data backing Project AASTHA `v0.2.0` (`MoNCE-Tri v3`, `Mondrian 3-Way HITL`, `Matcher-XGBoost SNR Gate`, `CW-ALG v3` + TrOCR RxHand, `HMAC-SHA256 Sybil Guard`, and Multi-Chain Milestone Escrow).

## Directory Layout

```text
database/
├── migrations/
│   ├── V1__core_campaigns_and_donors.sql
│   ├── V2__monce_tri_triage_audit.sql
│   ├── V3__cw_alg_rx_and_benign_attestations.sql
│   └── V4__blockchain_escrow_ledger.sql
├── seed/
│   └── sample_bangladesh_campaigns.sql
└── README.md
```

## Entity-Relationship Overview

```mermaid
erDiagram
    hospitals ||--o{ beneficiaries : "primary_hospital"
    hospitals ||--o{ campaigns : "verifies"
    beneficiaries ||--o{ campaigns : "creates"
    donors ||--o{ donations : "makes"
    campaigns ||--o{ donations : "receives"
    campaigns ||--o{ monce_tri_evaluations : "audited_by"
    monce_tri_evaluations ||--o{ case_graph_edges : "evaluates"
    campaigns ||--o{ prescription_ocr_triage : "attaches_rx"
    campaigns ||--o{ moderator_benign_attestations : "source_or_target"
    campaigns ||--o| onchain_escrow_campaigns : "escrowed_in"
    onchain_escrow_campaigns ||--o{ escrow_milestones : "disburses_via"
```

## Migration Summary & Enforced Invariants

| Version | File | Tables | Key `v0.2.0` Constraints & Guarantees |
|---|---|---|---|
| `V1` | `V1__core_campaigns_and_donors.sql` | `hospitals`, `beneficiaries`, `campaigns`, `donors`, `donations` | Salted SHA-256 NID hashes, `script_type IN ('Bangla', 'Latin')`, BDT monetary floors, Bangladesh MFS/bank/on-chain gateways (`bkash`, `nagad`, `rocket`, `sslcommerz`, `bank_eft`, `onchain_usdc`). |
| `V2` | `V2__monce_tri_triage_audit.sql` | `monce_tri_evaluations`, `case_graph_edges` | Strict `[0, 1]` `monotonic_risk_score`, Mondrian `conformal_alpha` (default `0.0300`), `script_stratum` (`Bangla`/`Latin`), HITL-only `triage_decision IN ('auto-clear', 'human-review', 'auto-flag')` (never auto-rejects), `snr_gate_pruned_edges`, and `latency_ms`. |
| `V3` | `V3__cw_alg_rx_and_benign_attestations.sql` | `prescription_ocr_triage`, `moderator_benign_attestations` | CW-ALG v3 OOV abstention tracking (`oov_token_ratio`, `lexicon_abstained_count`, `selective_triage_tier`) and 64-hex `hmac_sha256_digest` + `expires_at > issued_at` + unique `nonce` blocking Sybil fake-benign-link injection. |
| `V4` | `V4__blockchain_escrow_ledger.sql` | `onchain_escrow_campaigns`, `escrow_milestones` | Multi-chain `chain_network IN ('Polygon', 'Arbitrum', 'Fabric')`, unique `tx_hash`, `gas_cost_bdt`, `total_released_bdt <= total_locked_bdt`, and verifier quorum tracking. |

## Synthetic Bangladesh Demo Seed (`seed/sample_bangladesh_campaigns.sql`)

The seed script is transactional and idempotent (`ON CONFLICT DO NOTHING`) and populates 5 end-to-end demo scenarios:

1. **`AASTHA-2026-BD-0001`** — Clean Dhaka Medical College Hospital pediatric cardiac surgery (`Latin`, `auto-clear`, `Polygon` escrow with Milestone 1 released).
2. **`AASTHA-2026-BD-0002`** — Clean Sunamganj haor flood relief (`Bangla`, `auto-clear`, 1 noisy edge pruned by SNR gate, `Fabric` consortium escrow).
3. **`AASTHA-2026-BD-0003`** — Flagged Chattogram oncology payment-redirect fraud (`Latin`, `auto-flag`, `payment_redirect_signal = 0.9978 >= 0.994`, held for HITL verifier review).
4. **`AASTHA-2026-BD-0004`** — Sybil fake-benign-link attack blocked (`Bangla`, `auto-flag`, forged `hmac_sha256_digest` + expired window marked `rejected_sybil_hmac`).
5. **`AASTHA-2026-BD-0005`** — Rajshahi Medical College Hospital Wilson disease prescription (`Latin`, CW-ALG v3 abstains on 3 OOV tokens and routes to `human-review`, `Arbitrum` escrow).

## Running Migrations with Flyway

### 1. Local PostgreSQL + Flyway CLI

```bash
createdb aastha_v020

flyway \
  -url=jdbc:postgresql://localhost:5432/aastha_v020 \
  -user=postgres \
  -password=postgres \
  -locations=filesystem:./migrations \
  migrate

flyway \
  -url=jdbc:postgresql://localhost:5432/aastha_v020 \
  -user=postgres \
  -password=postgres \
  -locations=filesystem:./migrations \
  info
```

### 2. Dockerized Flyway Run

```bash
docker run --rm --network host \
  -v "$PWD/migrations:/flyway/sql:ro" \
  flyway/flyway:10 \
  -url=jdbc:postgresql://localhost:5432/aastha_v020 \
  -user=postgres \
  -password=postgres \
  migrate
```

### 3. Load Bangladesh Synthetic Demo Seed

```bash
psql "postgresql://postgres:postgres@localhost:5432/aastha_v020" \
  -v ON_ERROR_STOP=1 \
  -f ./seed/sample_bangladesh_campaigns.sql
```
