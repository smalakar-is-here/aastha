-- =============================================================================
-- Project AASTHA v0.2.0 — Synthetic Bangladesh Demo Seed Data
-- 5 Representative Crowdfunding Verification Scenarios (Idempotent)
--   1. Clean Dhaka Medical College Surgery (Latin, auto-clear, Polygon escrow)
--   2. Clean Bangla Flood Relief in Sunamganj (Bangla, auto-clear, Fabric escrow)
--   3. Flagged Payment-Redirect Fraud (Latin, auto-flag, SNR gate edge kept)
--   4. Sybil Fake-Benign-Link Attack Blocked (Bangla, auto-flag, HMAC rejected)
--   5. Human-Review OOV Prescription (Latin, CW-ALG v3 OOV abstention, Arbitrum)
-- Team Anirban (UIU CSE Software Engineering Lab, Group 7)
-- Date: 2026-12-14
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. Verified Bangladesh Hospitals
-- -----------------------------------------------------------------------------
INSERT INTO hospitals (
    hospital_id, registration_code, name_en, name_bn, district, division,
    facility_type, verified_status, official_mfs_merchant_no,
    official_bank_acct_hash, contact_phone
) VALUES
(
    '11111111-1111-4111-8111-111111111101',
    'DGHS-DHAKA-DMCH-0001',
    'Dhaka Medical College Hospital',
    'ঢাকা মেডিকেল কলেজ হাসপাতাল',
    'Dhaka', 'Dhaka', 'public_tertiary', 'verified',
    '01700-900101',
    'a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f01',
    '+880-2-55165088'
),
(
    '11111111-1111-4111-8111-111111111102',
    'DGHS-CTG-CMCH-0002',
    'Chattogram Medical College Hospital',
    'চট্টগ্রাম মেডিকেল কলেজ হাসপাতাল',
    'Chattogram', 'Chattogram', 'public_tertiary', 'verified',
    '01800-900202',
    'b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f9002',
    '+880-31-619400'
),
(
    '11111111-1111-4111-8111-111111111103',
    'DGHS-RAJ-RMCH-0003',
    'Rajshahi Medical College Hospital',
    'রাজশাহী মেডিকেল কলেজ হাসপাতাল',
    'Rajshahi', 'Rajshahi', 'public_tertiary', 'verified',
    '01900-900303',
    'c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90a103',
    '+880-721-772150'
)
ON CONFLICT (hospital_id) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 2. Synthetic Beneficiaries
-- -----------------------------------------------------------------------------
INSERT INTO beneficiaries (
    beneficiary_id, full_name_en, full_name_bn, nid_sha256,
    district, upazila, phone_masked, primary_hospital_id, kyc_status
) VALUES
(
    '22222222-2222-4222-8222-222222222201',
    'Md. Rafiqul Islam', 'মো. রফিকুল ইসলাম',
    '1000000000000000000000000000000000000000000000000000000000000001',
    'Dhaka', 'Lalbagh', '+88017****4101',
    '11111111-1111-4111-8111-111111111101', 'verified'
),
(
    '22222222-2222-4222-8222-222222222202',
    'Mst. Ayesha Khatun', 'মোসা. আয়েশা খাতুন',
    '2000000000000000000000000000000000000000000000000000000000000002',
    'Sunamganj', 'Tahirpur', '+88018****5202',
    NULL, 'verified'
),
(
    '22222222-2222-4222-8222-222222222203',
    'Synthetic Fraud Actor A', 'সিনথেটিক প্রতারক ক',
    '3000000000000000000000000000000000000000000000000000000000000003',
    'Chattogram', 'Panchlaish', '+88016****6303',
    '11111111-1111-4111-8111-111111111102', 'flagged'
),
(
    '22222222-2222-4222-8222-222222222204',
    'Synthetic Sybil Cluster B', 'সিনথেটিক সিবিল ক্লাস্টার খ',
    '4000000000000000000000000000000000000000000000000000000000000004',
    'Dhaka', 'Mirpur', '+88015****7404',
    NULL, 'flagged'
),
(
    '22222222-2222-4222-8222-222222222205',
    'Nusrat Jahan Mim', 'নুসরাত জাহান মিম',
    '5000000000000000000000000000000000000000000000000000000000000005',
    'Rajshahi', 'Boalia', '+88019****8505',
    '11111111-1111-4111-8111-111111111103', 'pending_review'
)
ON CONFLICT (beneficiary_id) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 3. Five Synthetic Bangladesh Demo Campaigns
-- -----------------------------------------------------------------------------
INSERT INTO campaigns (
    campaign_id, campaign_code, beneficiary_id, hospital_id,
    title, description, category, script_type,
    target_amount_bdt, raised_amount_bdt, payout_channel, payout_account_ref,
    status, district, submitted_at, published_at, deadline_at
) VALUES
-- Case 1: Clean Dhaka Medical College Surgery (Latin, auto-clear)
(
    '33333333-3333-4333-8333-333333333301',
    'AASTHA-2026-BD-0001',
    '22222222-2222-4222-8222-222222222201',
    '11111111-1111-4111-8111-111111111101',
    'Pediatric Ventricular Septal Defect Surgery at Dhaka Medical College Hospital',
    'Seven-year-old patient admitted to DMCH Pediatric Cardiology Ward 4 requires urgent open-heart VSD closure. Direct escrow disbursement verified with hospital billing office.',
    'medical_surgery', 'Latin',
    350000.00, 185000.00, 'escrow_smart_contract', 'DMCH-ESCROW-0001',
    'active', 'Dhaka',
    '2026-12-01T04:00:00Z', '2026-12-01T05:30:00Z', '2027-01-15T18:00:00Z'
),
-- Case 2: Clean Bangla Flood Relief (Bangla, auto-clear)
(
    '33333333-3333-4333-8333-333333333302',
    'AASTHA-2026-BD-0002',
    '22222222-2222-4222-8222-222222222202',
    NULL,
    'সুনামগঞ্জ তাহিরপুর হাওর অঞ্চলের বন্যার্ত ১৫০ পরিবারের জন্য জরুরি খাদ্য ও ওষুধ সহায়তা',
    'অকাল পাহাড়ি ঢলে ক্ষতিগ্রস্ত তাহিরপুর উপজেলার ১৫০টি পরিবারের জন্য চাল, ডাল, বিশুদ্ধ খাবার পানি ও প্রাথমিক চিকিৎসা সামগ্রী বিতরণের স্বচ্ছ তহবিল। প্রতিটি ধাপ স্থানীয় স্বেচ্ছাসেবক ও যাচাইকারীর অনুমোদনে ছাড় করা হবে।',
    'disaster_relief', 'Bangla',
    250000.00, 142500.00, 'escrow_smart_contract', 'SUNAMGANJ-RELIEF-0002',
    'active', 'Sunamganj',
    '2026-12-03T06:00:00Z', '2026-12-03T07:15:00Z', '2027-01-10T18:00:00Z'
),
-- Case 3: Flagged Payment-Redirect Fraud (Latin, auto-flag, held for HITL)
(
    '33333333-3333-4333-8333-333333333303',
    'AASTHA-2026-BD-0003',
    '22222222-2222-4222-8222-222222222203',
    '11111111-1111-4111-8111-111111111102',
    'Urgent Leukemia Chemotherapy Appeal — Send Directly to Personal Number',
    'Claimed oncology emergency at Chattogram Medical College Hospital, but campaign text instructs donors to bypass escrow and send money directly to an unverified personal MFS wallet.',
    'medical_oncology', 'Latin',
    500000.00, 0.00, 'bkash_merchant', 'UNVERIFIED-PERSONAL-01699-000999',
    'flagged_hold', 'Chattogram',
    '2026-12-10T09:20:00Z', NULL, '2027-01-20T18:00:00Z'
),
-- Case 4: Sybil Fake-Benign-Link Attack Blocked (Bangla, auto-flag)
(
    '33333333-3333-4333-8333-333333333304',
    'AASTHA-2026-BD-0004',
    '22222222-2222-4222-8222-222222222204',
    NULL,
    'মিরপুর জরুরি চিকিৎসা তহবিল — অনুগ্রহ করে দ্রুত ব্যক্তিগত নগদ নম্বরে পাঠান',
    'সন্দেহজনক অ্যাকাউন্ট থেকে তৈরি জরুরি সাহায্যের আবেদন, যা ভুয়া বিনাইন অ্যাটেস্টেশন লিংকের মাধ্যমে ঢাকা মেডিকেল কলেজ হাসপাতালের যাচাইকৃত ক্যাম্পেইনের সাথে যুক্ত হওয়ার চেষ্টা করেছে।',
    'emergency_aid', 'Bangla',
    420000.00, 0.00, 'nagad_merchant', 'UNVERIFIED-SYBIL-01588-000888',
    'flagged_hold', 'Dhaka',
    '2026-12-12T11:10:00Z', NULL, '2027-01-25T18:00:00Z'
),
-- Case 5: Human-Review OOV Prescription (Latin, CW-ALG v3 human-review)
(
    '33333333-3333-4333-8333-333333333305',
    'AASTHA-2026-BD-0005',
    '22222222-2222-4222-8222-222222222205',
    '11111111-1111-4111-8111-111111111103',
    'Specialized Hepatic & Neurology Treatment at Rajshahi Medical College Hospital',
    'Patient diagnosed with rare Wilson disease variant at RMCH requires imported chelating therapy. Handwritten prescription contains low-frequency specialist drug tokens routed to pharmacist review.',
    'medical_surgery', 'Latin',
    280000.00, 45000.00, 'escrow_smart_contract', 'RMCH-ESCROW-0005',
    'under_review', 'Rajshahi',
    '2026-12-13T08:00:00Z', NULL, '2027-01-30T18:00:00Z'
)
ON CONFLICT (campaign_id) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 4. Synthetic Donors & Donations
-- -----------------------------------------------------------------------------
INSERT INTO donors (
    donor_id, display_name, email, phone_masked, preferred_script, is_anonymous_default
) VALUES
(
    '44444444-4444-4444-8444-444444444401',
    'Tanvir Ahmed', 'tanvir.demo@aastha.local', '+88017****1122', 'Latin', FALSE
),
(
    '44444444-4444-4444-8444-444444444402',
    'ফারহানা রহমান', 'farhana.demo@aastha.local', '+88018****3344', 'Bangla', FALSE
),
(
    '44444444-4444-4444-8444-444444444403',
    'Anonymous Well-Wisher', NULL, NULL, 'Bangla', TRUE
)
ON CONFLICT (donor_id) DO NOTHING;

INSERT INTO donations (
    donation_id, campaign_id, donor_id, amount_bdt, payment_gateway,
    gateway_tx_ref, payment_status, donor_note, donor_note_script, is_anonymous, donated_at
) VALUES
(
    '55555555-5555-4555-8555-555555555501',
    '33333333-3333-4333-8333-333333333301',
    '44444444-4444-4444-8444-444444444401',
    25000.00, 'bkash', 'BKASH-20261202-AASTHA-001', 'escrowed',
    'Wishing a speedy recovery after surgery at DMCH.', 'Latin', FALSE, '2026-12-02T10:15:00Z'
),
(
    '55555555-5555-4555-8555-555555555502',
    '33333333-3333-4333-8333-333333333302',
    '44444444-4444-4444-8444-444444444402',
    15000.00, 'nagad', 'NAGAD-20261204-AASTHA-002', 'escrowed',
    'সুনামগঞ্জের মানুষের পাশে আছি।', 'Bangla', FALSE, '2026-12-04T14:30:00Z'
),
(
    '55555555-5555-4555-8555-555555555503',
    '33333333-3333-4333-8333-333333333305',
    '44444444-4444-4444-8444-444444444403',
    10000.00, 'sslcommerz', 'SSLCZ-20261213-AASTHA-003', 'pending',
    'Holding in escrow until prescription review completes.', 'Latin', TRUE, '2026-12-13T12:00:00Z'
)
ON CONFLICT (donation_id) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 5. MoNCE-Tri v3 Triage Evaluations & Case Graph SNR Gate Audit
-- -----------------------------------------------------------------------------
INSERT INTO monce_tri_evaluations (
    evaluation_id, campaign_id, model_version, monotonic_risk_score,
    conformal_alpha, conformal_p_clean, conformal_p_fraud,
    triage_decision, script_stratum, snr_gate_threshold,
    snr_gate_pruned_edges, payment_redirect_signal, fast_path_used,
    latency_ms, feature_contributions, evaluated_at
) VALUES
(
    '66666666-6666-4666-8666-666666666601',
    '33333333-3333-4333-8333-333333333301',
    'monce-tri-v3.0', 0.041200, 0.0300, 0.941000, 0.012400,
    'auto-clear', 'Latin', 0.9940, 0, 0.004100, TRUE, 0.0612,
    '{"hospital_verified": -0.42, "payment_redirect": 0.00, "rx_ocr_confidence": -0.31}'::jsonb,
    '2026-12-01T04:01:00Z'
),
(
    '66666666-6666-4666-8666-666666666602',
    '33333333-3333-4333-8333-333333333302',
    'monce-tri-v3.0', 0.058400, 0.0300, 0.918500, 0.019800,
    'auto-clear', 'Bangla', 0.9940, 1, 0.011200, TRUE, 0.0644,
    '{"kyc_verified": -0.38, "noisy_edge_pruned": 0.00, "bangla_stratum_calibrated": 0.01}'::jsonb,
    '2026-12-03T06:01:00Z'
),
(
    '66666666-6666-4666-8666-666666666603',
    '33333333-3333-4333-8333-333333333303',
    'monce-tri-v3.0', 0.964500, 0.0300, 0.006200, 0.981400,
    'auto-flag', 'Latin', 0.9940, 3, 0.997800, TRUE, 0.0689,
    '{"payment_redirect": 0.74, "unverified_mfs_payout": 0.19, "snr_gate_retained_fraud_edge": 0.12}'::jsonb,
    '2026-12-10T09:20:05Z'
),
(
    '66666666-6666-4666-8666-666666666604',
    '33333333-3333-4333-8333-333333333304',
    'monce-tri-v3.0', 0.912300, 0.0300, 0.011500, 0.953200,
    'auto-flag', 'Bangla', 0.9940, 2, 0.995100, TRUE, 0.0715,
    '{"sybil_hmac_rejected": 0.58, "payment_redirect": 0.31, "unverified_mfs_payout": 0.14}'::jsonb,
    '2026-12-12T11:10:06Z'
),
(
    '66666666-6666-4666-8666-666666666605',
    '33333333-3333-4333-8333-333333333305',
    'monce-tri-v3.0', 0.428000, 0.0300, 0.214000, 0.189000,
    'human-review', 'Latin', 0.9940, 0, 0.021000, TRUE, 0.0651,
    '{"hospital_verified": -0.35, "rx_oov_deferral": 0.44, "kyc_pending": 0.18}'::jsonb,
    '2026-12-13T08:01:00Z'
)
ON CONFLICT (evaluation_id) DO NOTHING;

INSERT INTO case_graph_edges (
    edge_id, evaluation_id, source_campaign_id, target_campaign_id,
    edge_signal_type, raw_similarity, pruned_by_snr_gate
) VALUES
(
    '77777777-7777-4777-8777-777777777701',
    '66666666-6666-4666-8666-666666666603',
    '33333333-3333-4333-8333-333333333303',
    '33333333-3333-4333-8333-333333333304',
    'payment_redirect', 0.997800, FALSE
),
(
    '77777777-7777-4777-8777-777777777702',
    '66666666-6666-4666-8666-666666666602',
    '33333333-3333-4333-8333-333333333302',
    '33333333-3333-4333-8333-333333333301',
    'shared_document_phash', 0.612000, TRUE
)
ON CONFLICT (edge_id) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 6. CW-ALG v3 Prescription OCR Triage & HMAC-SHA256 Sybil Guard Attestations
-- -----------------------------------------------------------------------------
INSERT INTO prescription_ocr_triage (
    rx_triage_id, campaign_id, document_uri, document_sha256,
    ocr_model_version, raw_ocr_text, gated_rx_text,
    token_confidence_mean, oov_token_ratio, oov_tokens,
    lexicon_snapped_count, lexicon_abstained_count,
    selective_triage_tier, estimated_cer, pharmacist_verified,
    pharmacist_verifier_id, pharmacist_notes, latency_ms
) VALUES
(
    '88888888-8888-4888-8888-888888888801',
    '33333333-3333-4333-8333-333333333301',
    's3://aastha-rx-vault/dmch/rx_dmch_vsd_0001.png',
    'd1e2f3a4b5c60718293a4b5c6d7e8f90d1e2f3a4b5c60718293a4b5c6d7e8f01',
    'trocr-rxhand-cwalg-v3',
    'Tab. Furosemide 20mg 1+0+0; Syp. Enalapril 2.5mg; Echo VSD closure advised',
    'Tab. Furosemide 20mg 1+0+0; Syp. Enalapril 2.5mg; Echo VSD closure advised',
    0.9420, 0.0000, '[]'::jsonb, 2, 0,
    'auto-accept', 0.0410, TRUE,
    'PHARM-DMCH-04', 'Matches standard DMCH pediatric cardiology regimen.', 41.2500
),
(
    '88888888-8888-4888-8888-888888888802',
    '33333333-3333-4333-8333-333333333305',
    's3://aastha-rx-vault/rmch/rx_rmch_wilson_0005.png',
    'e2f3a4b5c60718293a4b5c6d7e8f90d1e2f3a4b5c60718293a4b5c6d7e8f9005',
    'trocr-rxhand-cwalg-v3',
    'Cap. Trientne 250mg BD; Tab. Zincacetat 50mg TDS; Ceruloplasmin assay',
    'Cap. Trientne [OOV-ABSTAIN] 250mg BD; Tab. Zincacetat [OOV-ABSTAIN] 50mg TDS; Ceruloplasmin [OOV-ABSTAIN] assay',
    0.6180, 0.3750, '["Trientne", "Zincacetat", "Ceruloplasmin"]'::jsonb, 1, 3,
    'human-review', 0.1840, FALSE,
    NULL, NULL, 48.7200
)
ON CONFLICT (rx_triage_id) DO NOTHING;

INSERT INTO moderator_benign_attestations (
    attestation_id, source_campaign_id, target_campaign_id,
    moderator_id, moderator_role, attestation_reason, nonce,
    hmac_sha256_digest, key_version, issued_at, expires_at,
    verification_status, rejection_reason
) VALUES
-- Valid HMAC-SHA256 benign attestation between two clean verified campaigns
(
    '99999999-9999-4999-8999-999999999901',
    '33333333-3333-4333-8333-333333333301',
    '33333333-3333-4333-8333-333333333302',
    'MOD-LEAD-001', 'lead_verifier',
    'Confirmed independent legitimate campaigns with shared regional relief volunteer photo template.',
    'nonce-valid-20261203-0001',
    '7f8e9d0c1b2a39485766554433221100ffeeddccbbaa99887766554433221101',
    'v2-hmac-2026', '2026-12-03T07:00:00Z', '2027-01-03T07:00:00Z',
    'valid', NULL
),
-- Blocked Sybil fake-benign-link attack (forged HMAC digest + expired window)
(
    '99999999-9999-4999-8999-999999999902',
    '33333333-3333-4333-8333-333333333304',
    '33333333-3333-4333-8333-333333333301',
    'MOD-SPOOF-999', 'ngo_auditor',
    'Attempted unauthorized benign link from Sybil campaign to clean DMCH surgery campaign.',
    'nonce-sybil-forged-20261212-0002',
    '0000000000000000deadbeefdeadbeef0000000000000000cafebabecafebabe',
    'v2-hmac-2026', '2026-12-10T00:00:00Z', '2026-12-11T00:00:00Z',
    'rejected_sybil_hmac',
    'HMAC-SHA256 digest verification failed and attestation expired; Sybil fake-benign-link injection blocked.'
)
ON CONFLICT (attestation_id) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 7. Blockchain Milestone Escrow Ledger (Polygon, Fabric, Arbitrum)
-- -----------------------------------------------------------------------------
INSERT INTO onchain_escrow_campaigns (
    escrow_id, campaign_id, chain_network, contract_address, tx_hash,
    escrow_status, total_locked_bdt, total_released_bdt, gas_cost_bdt,
    verifier_quorum_required, deployed_at
) VALUES
(
    'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa01',
    '33333333-3333-4333-8333-333333333301',
    'Polygon',
    '0xAA57A00000000000000000000000000000000001',
    '0x1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e70001',
    'active_disbursement', 185000.00, 75000.00, 1.8500, 2, '2026-12-01T05:35:00Z'
),
(
    'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa02',
    '33333333-3333-4333-8333-333333333302',
    'Fabric',
    'aastha-channel/escrow-cc-v020',
    'fabric-tx-20261203-sunamganj-escrow-0002',
    'active_disbursement', 142500.00, 60000.00, 0.0000, 2, '2026-12-03T07:20:00Z'
),
(
    'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa03',
    '33333333-3333-4333-8333-333333333305',
    'Arbitrum',
    '0xAA57A00000000000000000000000000000000005',
    '0x5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8091a2b0005',
    'deployed', 45000.00, 0.00, 3.4200, 2, '2026-12-13T08:30:00Z'
)
ON CONFLICT (escrow_id) DO NOTHING;

INSERT INTO escrow_milestones (
    milestone_id, escrow_id, milestone_index, title, evidence_type,
    allocation_bdt, status, verifier_signoffs, evidence_ipfs_cid,
    tx_hash, chain_network, gas_cost_bdt, released_at
) VALUES
(
    'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01',
    'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa01', 1,
    'DMCH Pre-Operative Diagnostics & Ward Admission',
    'hospital_admission', 75000.00, 'released', 2,
    'bafybeigdmchadmission0001aastha',
    '0x91a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e1001',
    'Polygon', 1.4200, '2026-12-05T09:00:00Z'
),
(
    'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb02',
    'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa01', 2,
    'Open-Heart VSD Surgery & ICU Settlement',
    'surgery_invoice', 275000.00, 'locked', 0,
    NULL, NULL, 'Polygon', 0.0000, NULL
),
(
    'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb03',
    'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa02', 1,
    'Phase 1 Dry Rations & Oral Saline Dispatch (Tahirpur)',
    'relief_distribution_manifest', 60000.00, 'released', 2,
    'bafybeigsunamganjphase10002aastha',
    'fabric-tx-20261206-sunamganj-m1-0002',
    'Fabric', 0.0000, '2026-12-06T11:30:00Z'
),
(
    'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb04',
    'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa03', 1,
    'Pharmacist-Verified Chelating Medication Procurement',
    'prescription_verified', 120000.00, 'evidence_submitted', 1,
    'bafybeigrmchwilsonrx0005aastha',
    NULL, 'Arbitrum', 0.0000, NULL
)
ON CONFLICT (milestone_id) DO NOTHING;

COMMIT;
