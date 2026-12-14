-- =============================================================================
-- Project AASTHA v0.2.0 — Flyway Migration V1
-- Core Campaigns, Beneficiaries, Hospitals, and Donors Schema (PostgreSQL 15+)
-- Team Anirban (UIU CSE Software Engineering Lab, Group 7)
-- Date: 2026-12-14
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Shared trigger function to maintain updated_at timestamps across tables
CREATE OR REPLACE FUNCTION aastha_set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- -----------------------------------------------------------------------------
-- 1. Hospitals & Verified Medical Institutions (Bangladesh DGHS Registry)
-- -----------------------------------------------------------------------------
CREATE TABLE hospitals (
    hospital_id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    registration_code        VARCHAR(64) NOT NULL UNIQUE,
    name_en                  VARCHAR(200) NOT NULL,
    name_bn                  VARCHAR(200),
    district                 VARCHAR(80) NOT NULL,
    division                 VARCHAR(60) NOT NULL,
    facility_type            VARCHAR(40) NOT NULL
        CHECK (facility_type IN (
            'public_tertiary',
            'private_hospital',
            'district_hospital',
            'specialized_institute',
            'ngo_clinic'
        )),
    verified_status          VARCHAR(24) NOT NULL DEFAULT 'pending'
        CHECK (verified_status IN ('pending', 'verified', 'suspended')),
    official_mfs_merchant_no VARCHAR(32),
    official_bank_acct_hash  CHAR(64)
        CHECK (official_bank_acct_hash IS NULL OR official_bank_acct_hash ~ '^[0-9a-f]{64}$'),
    contact_phone            VARCHAR(32),
    created_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_hospitals_district_status
    ON hospitals (district, verified_status);

CREATE TRIGGER trg_hospitals_updated_at
    BEFORE UPDATE ON hospitals
    FOR EACH ROW
    EXECUTE FUNCTION aastha_set_updated_at();

-- -----------------------------------------------------------------------------
-- 2. Beneficiaries (Privacy-Preserving Salted NID Hash)
-- -----------------------------------------------------------------------------
CREATE TABLE beneficiaries (
    beneficiary_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name_en        VARCHAR(160) NOT NULL,
    full_name_bn        VARCHAR(160),
    nid_sha256          CHAR(64) NOT NULL UNIQUE
        CHECK (nid_sha256 ~ '^[0-9a-f]{64}$'),
    district            VARCHAR(80) NOT NULL,
    upazila             VARCHAR(80),
    phone_masked        VARCHAR(24) NOT NULL,
    primary_hospital_id UUID REFERENCES hospitals (hospital_id) ON DELETE SET NULL,
    kyc_status          VARCHAR(24) NOT NULL DEFAULT 'unverified'
        CHECK (kyc_status IN ('unverified', 'pending_review', 'verified', 'flagged')),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_beneficiaries_hospital
    ON beneficiaries (primary_hospital_id);

CREATE INDEX idx_beneficiaries_district_kyc
    ON beneficiaries (district, kyc_status);

CREATE TRIGGER trg_beneficiaries_updated_at
    BEFORE UPDATE ON beneficiaries
    FOR EACH ROW
    EXECUTE FUNCTION aastha_set_updated_at();

-- -----------------------------------------------------------------------------
-- 3. Campaigns (Bangla / Latin Script-Aware Crowdfunding Appeals)
-- -----------------------------------------------------------------------------
CREATE TABLE campaigns (
    campaign_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_code      VARCHAR(40) NOT NULL UNIQUE,
    beneficiary_id     UUID NOT NULL REFERENCES beneficiaries (beneficiary_id) ON DELETE RESTRICT,
    hospital_id        UUID REFERENCES hospitals (hospital_id) ON DELETE SET NULL,
    title              VARCHAR(240) NOT NULL,
    description        TEXT NOT NULL,
    category           VARCHAR(40) NOT NULL
        CHECK (category IN (
            'medical_surgery',
            'medical_oncology',
            'disaster_relief',
            'education',
            'emergency_aid',
            'community_welfare'
        )),
    script_type        VARCHAR(16) NOT NULL
        CHECK (script_type IN ('Bangla', 'Latin')),
    target_amount_bdt  NUMERIC(14, 2) NOT NULL CHECK (target_amount_bdt > 0),
    raised_amount_bdt  NUMERIC(14, 2) NOT NULL DEFAULT 0.00 CHECK (raised_amount_bdt >= 0),
    payout_channel     VARCHAR(32) NOT NULL
        CHECK (payout_channel IN (
            'hospital_direct_bank',
            'bkash_merchant',
            'nagad_merchant',
            'rocket_merchant',
            'escrow_smart_contract'
        )),
    payout_account_ref VARCHAR(128) NOT NULL,
    status             VARCHAR(32) NOT NULL DEFAULT 'draft'
        CHECK (status IN (
            'draft',
            'under_review',
            'active',
            'flagged_hold',
            'paused',
            'funded',
            'disbursed',
            'closed'
        )),
    district           VARCHAR(80) NOT NULL,
    submitted_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at       TIMESTAMPTZ,
    deadline_at        TIMESTAMPTZ,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_campaigns_deadline_after_submit
        CHECK (deadline_at IS NULL OR deadline_at > submitted_at)
);

CREATE INDEX idx_campaigns_beneficiary
    ON campaigns (beneficiary_id);

CREATE INDEX idx_campaigns_hospital
    ON campaigns (hospital_id);

CREATE INDEX idx_campaigns_status_script
    ON campaigns (status, script_type);

CREATE INDEX idx_campaigns_district_submitted
    ON campaigns (district, submitted_at DESC);

CREATE TRIGGER trg_campaigns_updated_at
    BEFORE UPDATE ON campaigns
    FOR EACH ROW
    EXECUTE FUNCTION aastha_set_updated_at();

-- -----------------------------------------------------------------------------
-- 4. Donors
-- -----------------------------------------------------------------------------
CREATE TABLE donors (
    donor_id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    display_name         VARCHAR(120) NOT NULL,
    email                VARCHAR(160) UNIQUE,
    phone_masked         VARCHAR(24),
    preferred_script     VARCHAR(16) NOT NULL DEFAULT 'Bangla'
        CHECK (preferred_script IN ('Bangla', 'Latin')),
    is_anonymous_default BOOLEAN NOT NULL DEFAULT FALSE,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- 5. Donations (bKash, Nagad, Rocket, SSLCommerz, Bank EFT, On-Chain)
-- -----------------------------------------------------------------------------
CREATE TABLE donations (
    donation_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id       UUID NOT NULL REFERENCES campaigns (campaign_id) ON DELETE RESTRICT,
    donor_id          UUID REFERENCES donors (donor_id) ON DELETE SET NULL,
    amount_bdt        NUMERIC(14, 2) NOT NULL CHECK (amount_bdt > 0),
    payment_gateway   VARCHAR(32) NOT NULL
        CHECK (payment_gateway IN (
            'bkash',
            'nagad',
            'rocket',
            'sslcommerz',
            'bank_eft',
            'onchain_usdc'
        )),
    gateway_tx_ref    VARCHAR(128) NOT NULL UNIQUE,
    payment_status    VARCHAR(24) NOT NULL DEFAULT 'pending'
        CHECK (payment_status IN ('pending', 'settled', 'escrowed', 'refunded', 'failed')),
    donor_note        TEXT,
    donor_note_script VARCHAR(16)
        CHECK (donor_note_script IS NULL OR donor_note_script IN ('Bangla', 'Latin')),
    is_anonymous      BOOLEAN NOT NULL DEFAULT FALSE,
    donated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_donations_campaign_status
    ON donations (campaign_id, payment_status, donated_at DESC);

CREATE INDEX idx_donations_donor
    ON donations (donor_id);
