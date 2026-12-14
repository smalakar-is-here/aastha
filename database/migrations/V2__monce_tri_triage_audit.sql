-- =============================================================================
-- Project AASTHA v0.2.0 — Flyway Migration V2
-- MoNCE-Tri v3 Monotonic Risk Scoring, Mondrian Conformal Triage & SNR Gate Audit
-- Team Anirban (UIU CSE Software Engineering Lab, Group 7)
-- Date: 2026-12-14
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. MoNCE-Tri Evaluations Audit Table
--    Enforces HITL-only triage decisions ('auto-clear', 'human-review', 'auto-flag')
--    — never auto-rejects a campaign without human verifier sign-off.
-- -----------------------------------------------------------------------------
CREATE TABLE monce_tri_evaluations (
    evaluation_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id             UUID NOT NULL REFERENCES campaigns (campaign_id) ON DELETE CASCADE,
    model_version           VARCHAR(40) NOT NULL DEFAULT 'monce-tri-v3.0',
    monotonic_risk_score    NUMERIC(8, 6) NOT NULL
        CHECK (monotonic_risk_score >= 0.000000 AND monotonic_risk_score <= 1.000000),
    conformal_alpha         NUMERIC(6, 4) NOT NULL DEFAULT 0.0300
        CHECK (conformal_alpha > 0.0000 AND conformal_alpha < 1.0000),
    conformal_p_clean       NUMERIC(8, 6) NOT NULL
        CHECK (conformal_p_clean >= 0.000000 AND conformal_p_clean <= 1.000000),
    conformal_p_fraud       NUMERIC(8, 6) NOT NULL
        CHECK (conformal_p_fraud >= 0.000000 AND conformal_p_fraud <= 1.000000),
    triage_decision         VARCHAR(24) NOT NULL
        CHECK (triage_decision IN ('auto-clear', 'human-review', 'auto-flag')),
    script_stratum          VARCHAR(16) NOT NULL
        CHECK (script_stratum IN ('Bangla', 'Latin')),
    snr_gate_threshold      NUMERIC(6, 4) NOT NULL DEFAULT 0.9940
        CHECK (snr_gate_threshold >= 0.0000 AND snr_gate_threshold <= 1.0000),
    snr_gate_pruned_edges   INTEGER NOT NULL DEFAULT 0
        CHECK (snr_gate_pruned_edges >= 0),
    payment_redirect_signal NUMERIC(8, 6) NOT NULL DEFAULT 0.000000
        CHECK (payment_redirect_signal >= 0.000000 AND payment_redirect_signal <= 1.000000),
    fast_path_used          BOOLEAN NOT NULL DEFAULT TRUE,
    latency_ms              NUMERIC(10, 4) NOT NULL
        CHECK (latency_ms >= 0.0000),
    feature_contributions   JSONB NOT NULL DEFAULT '{}'::jsonb,
    human_verifier_id       VARCHAR(64),
    human_override_decision VARCHAR(24)
        CHECK (human_override_decision IS NULL OR human_override_decision IN (
            'approved',
            'needs_more_evidence',
            'rejected_by_human'
        )),
    human_reviewed_at       TIMESTAMPTZ,
    evaluated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_human_review_fields_consistent
        CHECK (
            (human_override_decision IS NULL AND human_reviewed_at IS NULL)
            OR (human_override_decision IS NOT NULL AND human_verifier_id IS NOT NULL AND human_reviewed_at IS NOT NULL)
        )
);

CREATE INDEX idx_monce_tri_campaign_evaluated
    ON monce_tri_evaluations (campaign_id, evaluated_at DESC);

CREATE INDEX idx_monce_tri_stratum_decision
    ON monce_tri_evaluations (script_stratum, triage_decision, evaluated_at DESC);

CREATE INDEX idx_monce_tri_pending_hitl
    ON monce_tri_evaluations (triage_decision, evaluated_at DESC)
    WHERE human_override_decision IS NULL AND triage_decision IN ('human-review', 'auto-flag');

-- -----------------------------------------------------------------------------
-- 2. Cross-Campaign Case Graph Edges (Matcher-XGBoost SNR Gate Audit)
-- -----------------------------------------------------------------------------
CREATE TABLE case_graph_edges (
    edge_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    evaluation_id      UUID NOT NULL REFERENCES monce_tri_evaluations (evaluation_id) ON DELETE CASCADE,
    source_campaign_id UUID NOT NULL REFERENCES campaigns (campaign_id) ON DELETE CASCADE,
    target_campaign_id UUID NOT NULL REFERENCES campaigns (campaign_id) ON DELETE CASCADE,
    edge_signal_type   VARCHAR(40) NOT NULL
        CHECK (edge_signal_type IN (
            'payment_redirect',
            'shared_phone_hash',
            'shared_document_phash',
            'shared_payout_account',
            'benign_attestation'
        )),
    raw_similarity     NUMERIC(8, 6) NOT NULL
        CHECK (raw_similarity >= 0.000000 AND raw_similarity <= 1.000000),
    pruned_by_snr_gate BOOLEAN NOT NULL DEFAULT FALSE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_case_graph_distinct_campaigns
        CHECK (source_campaign_id <> target_campaign_id)
);

CREATE INDEX idx_case_graph_edges_eval
    ON case_graph_edges (evaluation_id);

CREATE INDEX idx_case_graph_edges_source_target
    ON case_graph_edges (source_campaign_id, target_campaign_id);
