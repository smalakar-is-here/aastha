-- =============================================================================
-- Project AASTHA v0.2.0 — Flyway Migration V3
-- CW-ALG v3 Prescription OCR Triage & HMAC-SHA256 Sybil-Guard Benign Attestations
-- Team Anirban (UIU CSE Software Engineering Lab, Group 7)
-- Date: 2026-12-14
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Prescription OCR Triage (CW-ALG v3 + TrOCR RxHand Selective Deferral)
-- -----------------------------------------------------------------------------
CREATE TABLE prescription_ocr_triage (
    rx_triage_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id             UUID NOT NULL REFERENCES campaigns (campaign_id) ON DELETE CASCADE,
    document_uri            TEXT NOT NULL,
    document_sha256         CHAR(64) NOT NULL
        CHECK (document_sha256 ~ '^[0-9a-f]{64}$'),
    ocr_model_version       VARCHAR(40) NOT NULL DEFAULT 'trocr-rxhand-cwalg-v3',
    raw_ocr_text            TEXT NOT NULL,
    gated_rx_text           TEXT NOT NULL,
    token_confidence_mean   NUMERIC(6, 4) NOT NULL
        CHECK (token_confidence_mean >= 0.0000 AND token_confidence_mean <= 1.0000),
    oov_token_ratio         NUMERIC(6, 4) NOT NULL DEFAULT 0.0000
        CHECK (oov_token_ratio >= 0.0000 AND oov_token_ratio <= 1.0000),
    oov_tokens              JSONB NOT NULL DEFAULT '[]'::jsonb,
    lexicon_snapped_count   INTEGER NOT NULL DEFAULT 0 CHECK (lexicon_snapped_count >= 0),
    lexicon_abstained_count INTEGER NOT NULL DEFAULT 0 CHECK (lexicon_abstained_count >= 0),
    selective_triage_tier   VARCHAR(24) NOT NULL
        CHECK (selective_triage_tier IN ('auto-accept', 'human-review', 'auto-flag')),
    estimated_cer           NUMERIC(6, 4)
        CHECK (estimated_cer IS NULL OR (estimated_cer >= 0.0000 AND estimated_cer <= 1.0000)),
    pharmacist_verified     BOOLEAN NOT NULL DEFAULT FALSE,
    pharmacist_verifier_id  VARCHAR(64),
    pharmacist_notes        TEXT,
    latency_ms              NUMERIC(10, 4) NOT NULL CHECK (latency_ms >= 0.0000),
    processed_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rx_triage_campaign_processed
    ON prescription_ocr_triage (campaign_id, processed_at DESC);

CREATE INDEX idx_rx_triage_tier_pending
    ON prescription_ocr_triage (selective_triage_tier, processed_at DESC)
    WHERE pharmacist_verified = FALSE;

-- -----------------------------------------------------------------------------
-- 2. Moderator Benign Attestations (HMAC-SHA256 Sybil Guard with Expiry)
--    Prevents fake-benign-link Sybil injection attacks against the case graph.
-- -----------------------------------------------------------------------------
CREATE TABLE moderator_benign_attestations (
    attestation_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_campaign_id  UUID NOT NULL REFERENCES campaigns (campaign_id) ON DELETE CASCADE,
    target_campaign_id  UUID NOT NULL REFERENCES campaigns (campaign_id) ON DELETE CASCADE,
    moderator_id        VARCHAR(64) NOT NULL,
    moderator_role      VARCHAR(32) NOT NULL
        CHECK (moderator_role IN ('lead_verifier', 'hospital_liaison', 'ngo_auditor')),
    attestation_reason  VARCHAR(240) NOT NULL,
    nonce               VARCHAR(64) NOT NULL UNIQUE,
    hmac_sha256_digest  CHAR(64) NOT NULL
        CHECK (hmac_sha256_digest ~ '^[0-9a-f]{64}$'),
    key_version         VARCHAR(24) NOT NULL DEFAULT 'v2-hmac-2026',
    issued_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at          TIMESTAMPTZ NOT NULL,
    verification_status VARCHAR(24) NOT NULL DEFAULT 'valid'
        CHECK (verification_status IN (
            'valid',
            'expired',
            'revoked',
            'rejected_sybil_hmac'
        )),
    revoked_at          TIMESTAMPTZ,
    rejection_reason    TEXT,
    CONSTRAINT chk_benign_attestation_distinct_campaigns
        CHECK (source_campaign_id <> target_campaign_id),
    CONSTRAINT chk_benign_attestation_expiry_after_issue
        CHECK (expires_at > issued_at),
    CONSTRAINT chk_benign_attestation_revoked_consistent
        CHECK (
            (verification_status <> 'revoked' AND revoked_at IS NULL)
            OR (verification_status = 'revoked' AND revoked_at IS NOT NULL)
        )
);

CREATE INDEX idx_benign_attestations_pair
    ON moderator_benign_attestations (source_campaign_id, target_campaign_id);

CREATE INDEX idx_benign_attestations_status_expiry
    ON moderator_benign_attestations (verification_status, expires_at);
