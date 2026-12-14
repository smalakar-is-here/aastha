-- Operational Fraud, Fairness & Escrow Audit Queries for Project AASTHA v0.2.0

-- 1. Bilingual Triage Split (Bangla vs Latin)
SELECT script_stratum, triage_decision, COUNT(*) AS campaign_count,
       ROUND(AVG(monotonic_risk_score), 4) AS avg_risk
FROM monce_tri_evaluations
GROUP BY script_stratum, triage_decision;

-- 2. Blocked Sybil Unattested Benign-Link Attempts
SELECT campaign_id, linked_campaign_id, attestation_valid
FROM moderator_benign_attestations
WHERE attestation_valid = 0;

-- 3. High-Risk Payment-Redirect Cases (SNR Gate >= 0.994)
SELECT campaign_id, monotonic_risk_score, triage_decision
FROM monce_tri_evaluations
WHERE triage_decision = 'AUTO_FLAG'
ORDER BY monotonic_risk_score DESC;

-- 4. CW-ALG v3 Pharmacist Review Queue (OOV Prescriptions)
SELECT campaign_id, raw_ocr_token, resolved_medicine, rx_triage_decision
FROM prescription_ocr_triage
WHERE rx_triage_decision = 'PHARMACIST_REVIEW';

-- 5. On-Chain Escrow Milestone Reconciliation
SELECT chain_network, COUNT(*) AS escrow_count,
       ROUND(AVG(gas_cost_bdt), 2) AS avg_gas_bdt
FROM onchain_escrow_campaigns
GROUP BY chain_network;
