-- =============================================================================
-- Project AASTHA v0.2.0 — Flyway Migration V4
-- Blockchain Milestone Escrow Ledger (Polygon, Arbitrum, Hyperledger Fabric)
-- Team Anirban (UIU CSE Software Engineering Lab, Group 7)
-- Date: 2026-12-14
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. On-Chain Escrow Campaigns
-- -----------------------------------------------------------------------------
CREATE TABLE onchain_escrow_campaigns (
    escrow_id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id              UUID NOT NULL UNIQUE REFERENCES campaigns (campaign_id) ON DELETE RESTRICT,
    chain_network            VARCHAR(24) NOT NULL
        CHECK (chain_network IN ('Polygon', 'Arbitrum', 'Fabric')),
    contract_address         VARCHAR(128) NOT NULL,
    tx_hash                  VARCHAR(128) NOT NULL UNIQUE,
    escrow_status            VARCHAR(24) NOT NULL DEFAULT 'deployed'
        CHECK (escrow_status IN (
            'deployed',
            'funding',
            'active_disbursement',
            'completed',
            'frozen',
            'refunded'
        )),
    total_locked_bdt         NUMERIC(14, 2) NOT NULL DEFAULT 0.00 CHECK (total_locked_bdt >= 0),
    total_released_bdt       NUMERIC(14, 2) NOT NULL DEFAULT 0.00 CHECK (total_released_bdt >= 0),
    gas_cost_bdt             NUMERIC(10, 4) NOT NULL DEFAULT 0.0000 CHECK (gas_cost_bdt >= 0),
    verifier_quorum_required SMALLINT NOT NULL DEFAULT 2 CHECK (verifier_quorum_required >= 1),
    deployed_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_escrow_released_le_locked
        CHECK (total_released_bdt <= total_locked_bdt)
);

CREATE INDEX idx_onchain_escrow_network_status
    ON onchain_escrow_campaigns (chain_network, escrow_status);

CREATE TRIGGER trg_onchain_escrow_campaigns_updated_at
    BEFORE UPDATE ON onchain_escrow_campaigns
    FOR EACH ROW
    EXECUTE FUNCTION aastha_set_updated_at();

-- -----------------------------------------------------------------------------
-- 2. Escrow Milestones (Milestone-Gated Disbursement & Verifier Sign-Offs)
-- -----------------------------------------------------------------------------
CREATE TABLE escrow_milestones (
    milestone_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    escrow_id         UUID NOT NULL REFERENCES onchain_escrow_campaigns (escrow_id) ON DELETE CASCADE,
    milestone_index   SMALLINT NOT NULL CHECK (milestone_index >= 1),
    title             VARCHAR(180) NOT NULL,
    evidence_type     VARCHAR(40) NOT NULL
        CHECK (evidence_type IN (
            'hospital_admission',
            'prescription_verified',
            'surgery_invoice',
            'relief_distribution_manifest',
            'discharge_summary'
        )),
    allocation_bdt    NUMERIC(14, 2) NOT NULL CHECK (allocation_bdt > 0),
    status            VARCHAR(24) NOT NULL DEFAULT 'locked'
        CHECK (status IN (
            'locked',
            'evidence_submitted',
            'verifier_approved',
            'released',
            'disputed'
        )),
    verifier_signoffs SMALLINT NOT NULL DEFAULT 0 CHECK (verifier_signoffs >= 0),
    evidence_ipfs_cid VARCHAR(128),
    tx_hash           VARCHAR(128) UNIQUE,
    chain_network     VARCHAR(24) NOT NULL
        CHECK (chain_network IN ('Polygon', 'Arbitrum', 'Fabric')),
    gas_cost_bdt      NUMERIC(10, 4) NOT NULL DEFAULT 0.0000 CHECK (gas_cost_bdt >= 0),
    released_at       TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_escrow_milestone_order
        UNIQUE (escrow_id, milestone_index),
    CONSTRAINT chk_milestone_release_tx_consistent
        CHECK (
            (status <> 'released' AND released_at IS NULL)
            OR (status = 'released' AND tx_hash IS NOT NULL AND released_at IS NOT NULL)
        )
);

CREATE INDEX idx_escrow_milestones_escrow_status
    ON escrow_milestones (escrow_id, status);

CREATE INDEX idx_escrow_milestones_network
    ON escrow_milestones (chain_network);

CREATE TRIGGER trg_escrow_milestones_updated_at
    BEFORE UPDATE ON escrow_milestones
    FOR EACH ROW
    EXECUTE FUNCTION aastha_set_updated_at();
