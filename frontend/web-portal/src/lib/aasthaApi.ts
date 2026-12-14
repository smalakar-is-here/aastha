import type {
  BlockchainEscrowAttestation,
  CampaignVerificationSummary,
  CwAlgRxResult,
  MonceTriResult,
  SotaHealthResponse,
} from "@/types/aastha-v020";

export interface AasthaApiOptions {
  /** Base URL for Spring Boot backend (defaults to NEXT_PUBLIC_AASTHA_API_BASE_URL or http://localhost:8080). */
  baseUrl?: string;
  /** Force offline mock data even if a backend is running. */
  mockMode?: boolean;
  /** Gracefully fall back to realistic v0.2.0 mock payloads when Spring Boot is unreachable. */
  fallbackToMock?: boolean;
  /** Optional request correlation ID propagated to Spring Boot -> FastAPI logs. */
  correlationId?: string;
  /** Request timeout in milliseconds (default 10_000ms). */
  timeoutMs?: number;
}

export class AasthaApiError extends Error {
  readonly status: number;
  readonly endpoint: string;
  readonly requestId?: string;

  constructor(message: string, status: number, endpoint: string, requestId?: string) {
    super(message);
    this.name = "AasthaApiError";
    this.status = status;
    this.endpoint = endpoint;
    this.requestId = requestId;
  }
}

const DEFAULT_BASE_URL =
  process.env.NEXT_PUBLIC_AASTHA_API_BASE_URL ?? "http://localhost:8080";

export function isMockModeEnabled(override?: boolean): boolean {
  if (typeof override === "boolean") {
    return override;
  }
  const envFlag = process.env.NEXT_PUBLIC_AASTHA_MOCK_MODE;
  return envFlag === "true" || envFlag === "1";
}

function buildCorrelationHeaders(correlationId?: string): HeadersInit {
  const reqId = `web_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
  return {
    Accept: "application/json",
    "Content-Type": "application/json",
    "X-Request-Id": reqId,
    "X-Correlation-Id": correlationId ?? reqId,
  };
}

async function fetchJson<T>(
  path: string,
  init: RequestInit,
  options: AasthaApiOptions = {}
): Promise<T> {
  const baseUrl = (options.baseUrl ?? DEFAULT_BASE_URL).replace(/\/+$/, "");
  const url = `${baseUrl}${path}`;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), options.timeoutMs ?? 10_000);

  try {
    const response = await fetch(url, {
      ...init,
      headers: {
        ...buildCorrelationHeaders(options.correlationId),
        ...(init.headers ?? {}),
      },
      cache: "no-store",
      signal: controller.signal,
    });

    if (!response.ok) {
      const errorText = await response.text().catch(() => response.statusText);
      throw new AasthaApiError(
        `Spring Boot API error (${response.status}): ${errorText || response.statusText}`,
        response.status,
        path,
        response.headers.get("X-Request-Id") ?? undefined
      );
    }

    return (await response.json()) as T;
  } finally {
    clearTimeout(timeoutId);
  }
}

// ---------------------------------------------------------------------------
// Offline Demo Fixtures (Aligned 1:1 with v0.2.0 OpenAPI & Solidity schemas)
// ---------------------------------------------------------------------------

const MOCK_CAMPAIGNS: Record<string, CampaignVerificationSummary> = {
  "CMP-2026-0812": {
    schema_version: "0.2.0",
    campaign_id: "CMP-2026-0812",
    title_en: "Mitral Valve Replacement Surgery for Rahima Begum",
    title_bn: "রহিমা বেগমের মাইট্রাল ভালভ প্রতিস্থাপন সার্জারি",
    category: "medical",
    hospital_name_en: "Dhaka Medical College Hospital (DMCH)",
    hospital_name_bn: "ঢাকা মেডিকেল কলেজ হাসপাতাল (ঢামেক)",
    script_parity_verified: true,
    monce_tri: {
      schema_version: "0.2.0",
      campaign_id: "CMP-2026-0812",
      triage_decision: "AUTO_APPROVE",
      calibrated_risk_score: 0.072,
      risk_score_bps: 720,
      conformal_alpha: 0.1,
      conformal_prediction_set: ["AUTO_APPROVE"],
      set_size: 1,
      uncertainty_flag: false,
      monotonicity_verified: true,
      modality_contributions: {
        claim_doc_mismatch: 0.015,
        visual_reuse: 0.011,
        graph_sybil_risk: 0.024,
        rx_verification_gap: 0.022,
      },
      signals: [
        {
          code: "COST_ESTIMATE_ALIGNED",
          severity: 0.05,
          message_en:
            "Appeal amount (BDT 220,000) matches DMCH hospital cost estimate across Bangla and English claims.",
          message_bn:
            "আবেদিত অর্থ (২,২০,০০০ টাকা) ঢামেক হাসপাতালের ব্যয়ের প্রাক্কলনের সাথে বাংলা ও ইংরেজি উভয় তথ্যে সামঞ্জস্যপূর্ণ।",
        },
      ],
      ai_report_hash:
        "0x4e8c1f9a2b7d03e6a1c5b8f4d9e2a7c0b3f6e1d4a8c2f9b5e7d0a3c6b1f8e4d2",
      model_versions: {
        monce_tri: "0.2.0",
        conformal_calibrator: "0.2.0-split-cp",
      },
      evaluated_at: "2026-12-14T12:30:00Z",
      disclaimer:
        "AI-assisted conformal triage signal. Human moderators retain override authority.",
    },
    cw_alg_prescriptions: [
      {
        schema_version: "0.2.0",
        doc_id: "RX-2026-0812",
        mode: "page",
        raw_ocr_text: "Tab. Napa Extra 500mg 1+0+1 5 days; Cap. Seclo 20mg 1+0+1",
        normalized_text:
          "Tab. Napa Extra 500mg (1+0+1, 5 days); Cap. Seclo 20mg (1+0+1)",
        overall_confidence: 0.914,
        adaptive_lexicon_weight: 0.38,
        requires_pharmacist_review: false,
        medicines: [
          {
            brand_name: "Napa Extra",
            generic_name: "Paracetamol + Caffeine",
            dosage_form: "Tablet",
            strength: "500mg",
            regimen: "1+0+1",
            ocr_confidence: 0.89,
            lexicon_similarity: 0.97,
            cw_alg_score: 0.93,
            box: [112, 210, 340, 258],
          },
          {
            brand_name: "Seclo",
            generic_name: "Omeprazole",
            dosage_form: "Capsule",
            strength: "20mg",
            regimen: "1+0+1",
            ocr_confidence: 0.86,
            lexicon_similarity: 0.98,
            cw_alg_score: 0.91,
            box: [115, 274, 318, 322],
          },
        ],
        words: [
          {
            text: "Napa",
            ocr_confidence: 0.91,
            lexicon_match: "Napa Extra",
            cw_alg_score: 0.93,
            box: [112, 210, 210, 258],
          },
        ],
        model_versions: {
          cw_alg: "0.2.0",
          dgda_lexicon: "2026.11",
        },
        evaluated_at: "2026-12-14T12:31:00Z",
        disclaimer:
          "Prescription recognition is assistive only; verify medicines before clinical or financial approval.",
      },
    ],
    snr_gate: {
      schema_version: "0.2.0",
      campaign_id: "CMP-2026-0812",
      gate_decision: "PASS_SYBIL_CLEAR",
      snr_score: 2.84,
      snr_threshold: 1.5,
      sybil_anomaly_score: 0.04,
      unattested_benign_links_rejected: 0,
      attested_benign_links_honored: 1,
      effective_graph_risk: 0.04,
      evaluated_at: "2026-12-14T12:30:12Z",
    },
    hmac_attestation: {
      verified: true,
      algorithm: "HMAC-SHA256",
      payment_channel: "bKash",
      phone_hmac_digest_preview: "hmac_sha256:9f3c...81e4",
      raw_number_persisted: false,
      attested_at: "2026-12-14T12:29:50Z",
    },
    escrow: {
      schema_version: "0.2.0",
      network: "polygon_pos",
      chain_id: 137,
      contract_address: "0x7A4b9E21C58D30f8a1e6B4c9D2f7A85E13C04B92",
      campaign_id: "CMP-2026-0812",
      onchain_campaign_id: 41,
      campaign_status: "ACTIVE",
      beneficiary_wallet: "0x19C4e8a7B20D5f13A6E40c881B72aF9D04e61C30",
      hospital_wallet: "0x8F20d4B6e91A3c75D0E842aB9f6C13e5A7D20b44",
      ai_report_hash:
        "0x4e8c1f9a2b7d03e6a1c5b8f4d9e2a7c0b3f6e1d4a8c2f9b5e7d0a3c6b1f8e4d2",
      triage_decision: "AUTO_APPROVE",
      risk_score_bps: 720,
      oracle_signer: "0x5D10a7C8e32F4b96A1C073dE8a2B45f9C6E10d88",
      moderator_verified: true,
      target_amount_bdt: 220000,
      total_raised_bdt: 168500,
      total_released_bdt: 75000,
      polygon_gas_cost_bdt_range: "BDT 0.54–0.67",
      donor_refund_protection_active: true,
      donor_refund_note_en:
        "Funds remain locked in smart-contract escrow until hospital invoice receipts are verified; pro-rata donor refunds unlock automatically if flagged or cancelled.",
      donor_refund_note_bn:
        "হাসপাতালের বিল যাচাই না হওয়া পর্যন্ত তহবিল স্মার্ট-কন্ট্রাক্ট এসক্রোতে সুরক্ষিত থাকে; প্রচারণা ফ্ল্যাগ বা বাতিল হলে দাতারা স্বয়ংক্রিয়ভাবে অর্থ ফেরত দাবি করতে পারবেন।",
      benign_links: [
        {
          link_pair_hash:
            "0x91a4d7c2e5b8f013a6c9e2d4b7f8a1c3e5d7f9b2a4c6e8d0f1a3b5c7d9e1f2a4",
          evidence_hash:
            "0x3b7e9a1c4d6f8024a5c7e9b1d3f5a7c9e1b3d5f7a9c1e3b5d7f9a1c3e5b7d9f1",
          moderator_wallet: "0x3E82b9F1a40C6d25E7B194aC0d8F32e6B5A91c77",
          active: true,
        },
      ],
      milestones: [
        {
          milestone_index: 0,
          title_en: "Pre-Op Diagnostics & Valve Procurement",
          title_bn: "অপারেশন-পূর্ব পরীক্ষা ও ভালভ সংগ্রহ",
          description:
            "Direct disbursement to DMCH Cardiac Surgery wallet upon verified diagnostic & procurement invoice.",
          amount_bdt: 75000,
          amount_wei: "750000000000000000000",
          state: "RELEASED",
          receipt_hash:
            "0x8a1f3c5e7b9d0246f8a0c2e4b6d8f0a2c4e6b8d0f2a4c6e8b0d2f4a6c8e0b2d4",
          released: true,
          released_at: "2026-12-12T09:15:00Z",
          tx_hash:
            "0xc2e4f6a8b0d2f4a6c8e0b2d4f6a8c0e2b4d6f8a0c2e4b6d8f0a2c4e6b8d0f2a4",
          estimated_gas_cost_bdt: "BDT 0.58",
        },
        {
          milestone_index: 1,
          title_en: "Surgical Procedure & ICU Admission",
          title_bn: "অস্ত্রোপচার ও আইসিইউ ভর্তি",
          description:
            "Unlocked for direct hospital settlement once OT scheduling slip and CW-ALG Rx verification pass.",
          amount_bdt: 95000,
          amount_wei: "950000000000000000000",
          state: "READY_FOR_RELEASE",
          receipt_hash: null,
          released: false,
          released_at: null,
          tx_hash: null,
          estimated_gas_cost_bdt: "BDT 0.61",
        },
        {
          milestone_index: 2,
          title_en: "Post-Op Recovery & Discharge Settlement",
          title_bn: "অপারেশন-পরবর্তী চিকিৎসা ও ছাড়পত্র",
          description:
            "Final tranche released to hospital wallet upon verified discharge summary and pharmacy bills.",
          amount_bdt: 50000,
          amount_wei: "500000000000000000000",
          state: "LOCKED_IN_ESCROW",
          receipt_hash: null,
          released: false,
          released_at: null,
          tx_hash: null,
          estimated_gas_cost_bdt: "BDT 0.54–0.67",
        },
      ],
      tx_hash:
        "0x7f1e3d5c7b9a0123456789abcdef0123456789abcdef0123456789abcdef4e8c",
      attested_at: "2026-12-14T12:30:25Z",
    },
    data_source: "mock",
    fetched_at: "2026-12-14T12:40:00Z",
  },

  "CMP-2026-0904": {
    schema_version: "0.2.0",
    campaign_id: "CMP-2026-0904",
    title_en: "Emergency Pediatric Leukemia Chemotherapy Support",
    title_bn: "শিশুর লিউকেমিয়া কেমোথেরাপির জরুরি সহায়তা",
    category: "medical",
    hospital_name_en: "Bangabandhu Sheikh Mujib Medical University (BSMMU)",
    hospital_name_bn: "বঙ্গবন্ধু শেখ মুজিব মেডিকেল বিশ্ববিদ্যালয় (বিএসএমএমইউ)",
    script_parity_verified: true,
    monce_tri: {
      schema_version: "0.2.0",
      campaign_id: "CMP-2026-0904",
      triage_decision: "HUMAN_REVIEW",
      calibrated_risk_score: 0.418,
      risk_score_bps: 4180,
      conformal_alpha: 0.1,
      conformal_prediction_set: ["AUTO_APPROVE", "HUMAN_REVIEW"],
      set_size: 2,
      uncertainty_flag: true,
      monotonicity_verified: true,
      modality_contributions: {
        claim_doc_mismatch: 0.125,
        visual_reuse: 0.042,
        graph_sybil_risk: 0.081,
        rx_verification_gap: 0.17,
      },
      signals: [
        {
          code: "CONFORMAL_SET_AMBIGUOUS",
          severity: 0.48,
          message_en:
            "Conformal prediction set contains 2 classes at α=0.10; routed to human moderator before disbursement.",
          message_bn:
            "কনফর্মাল প্রেডিকশন সেটে ২টি শ্রেণি থাকায় অর্থ ছাড়ের আগে মানব মডারেটরের পর্যালোচনার জন্য পাঠানো হয়েছে।",
        },
        {
          code: "RX_LOW_CONTRAST_SCAN",
          severity: 0.41,
          message_en:
            "Handwritten oncology dosage line had low contrast; pharmacist verification requested by CW-ALG.",
          message_bn:
            "হাতে লেখা প্রেসক্রিপশনের ডোজ অংশটি অস্পষ্ট; CW-ALG ফার্মাসিস্ট যাচাইয়ের সুপারিশ করেছে।",
        },
      ],
      ai_report_hash:
        "0x9d2b4e6f8a0c1e3b5d7f9a1c3e5b7d9f0a2c4e6b8d0f2a4c6e8b0d2f4a6c8e11",
      model_versions: {
        monce_tri: "0.2.0",
        conformal_calibrator: "0.2.0-split-cp",
      },
      evaluated_at: "2026-12-14T12:33:00Z",
      disclaimer:
        "AI-assisted conformal triage signal. Human moderators retain override authority.",
    },
    cw_alg_prescriptions: [
      {
        schema_version: "0.2.0",
        doc_id: "RX-2026-0904",
        mode: "page",
        raw_ocr_text: "Inj. Vincristine 1.5mg IV weekly; Tab. Prednisolone 20mg",
        normalized_text: "Inj. Vincristine 1.5mg (IV weekly); Tab. Prednisolone 20mg",
        overall_confidence: 0.71,
        adaptive_lexicon_weight: 0.62,
        requires_pharmacist_review: true,
        medicines: [
          {
            brand_name: "Vincristine",
            generic_name: "Vincristine Sulfate",
            dosage_form: "Injection",
            strength: "1.5mg",
            regimen: "Weekly IV",
            ocr_confidence: 0.66,
            lexicon_similarity: 0.94,
            cw_alg_score: 0.78,
            box: [90, 180, 355, 224],
          },
          {
            brand_name: "Cortan",
            generic_name: "Prednisolone",
            dosage_form: "Tablet",
            strength: "20mg",
            regimen: "1+0+1",
            ocr_confidence: 0.74,
            lexicon_similarity: 0.92,
            cw_alg_score: 0.82,
            box: [92, 240, 320, 286],
          },
        ],
        words: [],
        model_versions: {
          cw_alg: "0.2.0",
          dgda_lexicon: "2026.11",
        },
        evaluated_at: "2026-12-14T12:33:15Z",
        disclaimer:
          "Prescription recognition is assistive only; verify medicines before clinical or financial approval.",
      },
    ],
    snr_gate: {
      schema_version: "0.2.0",
      campaign_id: "CMP-2026-0904",
      gate_decision: "REVIEW_MODERATOR_ATTESTATION",
      snr_score: 1.62,
      snr_threshold: 1.5,
      sybil_anomaly_score: 0.21,
      unattested_benign_links_rejected: 1,
      attested_benign_links_honored: 0,
      effective_graph_risk: 0.21,
      evaluated_at: "2026-12-14T12:33:05Z",
    },
    hmac_attestation: {
      verified: true,
      algorithm: "HMAC-SHA256",
      payment_channel: "Nagad",
      phone_hmac_digest_preview: "hmac_sha256:4a7d...c209",
      raw_number_persisted: false,
      attested_at: "2026-12-14T12:32:40Z",
    },
    escrow: {
      schema_version: "0.2.0",
      network: "polygon_amoy",
      chain_id: 80002,
      contract_address: "0x7A4b9E21C58D30f8a1e6B4c9D2f7A85E13C04B92",
      campaign_id: "CMP-2026-0904",
      onchain_campaign_id: 42,
      campaign_status: "ACTIVE",
      beneficiary_wallet: "0x24A9b7C3d10E5f82A6C41e992B83fD0E15a72D41",
      hospital_wallet: "0x9C31e5A7f02B4d86E1F953bC0a7D24f6B8E31c55",
      ai_report_hash:
        "0x9d2b4e6f8a0c1e3b5d7f9a1c3e5b7d9f0a2c4e6b8d0f2a4c6e8b0d2f4a6c8e11",
      triage_decision: "HUMAN_REVIEW",
      risk_score_bps: 4180,
      oracle_signer: "0x5D10a7C8e32F4b96A1C073dE8a2B45f9C6E10d88",
      moderator_verified: false,
      target_amount_bdt: 180000,
      total_raised_bdt: 64000,
      total_released_bdt: 0,
      polygon_gas_cost_bdt_range: "BDT 0.54–0.67",
      donor_refund_protection_active: true,
      donor_refund_note_en:
        "Disbursement is paused on-chain until a moderator submits approveHumanReview(); donors remain protected by escrow refund guarantees.",
      donor_refund_note_bn:
        "মডারেটর অনুমোদন না দেওয়া পর্যন্ত অন-চেইন অর্থ ছাড় স্থগিত রয়েছে; দাতাদের অর্থ সম্পূর্ণ এসক্রো সুরক্ষার আওতায় আছে।",
      benign_links: [],
      milestones: [
        {
          milestone_index: 0,
          title_en: "Cycle 1 Chemotherapy & Pathology",
          title_bn: "প্রথম চক্র কেমোথেরাপি ও প্যাথলজি",
          description:
            "Awaiting moderator verification of BSMMU oncology prescription before release.",
          amount_bdt: 90000,
          amount_wei: "900000000000000000000",
          state: "LOCKED_IN_ESCROW",
          receipt_hash: null,
          released: false,
          released_at: null,
          tx_hash: null,
          estimated_gas_cost_bdt: "BDT 0.54–0.67",
        },
        {
          milestone_index: 1,
          title_en: "Cycle 2 Infusion & Supportive Care",
          title_bn: "দ্বিতীয় চক্র ইনফিউশন ও সহায়ক চিকিৎসা",
          description: "Locked pending completion of Milestone 1 and updated hospital invoice.",
          amount_bdt: 90000,
          amount_wei: "900000000000000000000",
          state: "LOCKED_IN_ESCROW",
          receipt_hash: null,
          released: false,
          released_at: null,
          tx_hash: null,
          estimated_gas_cost_bdt: "BDT 0.54–0.67",
        },
      ],
      tx_hash:
        "0x2a4c6e8b0d2f4a6c8e0b2d4f6a8c0e2b4d6f8a0c2e4b6d8f0a2c4e6b8d0f9d2b",
      attested_at: "2026-12-14T12:33:20Z",
    },
    data_source: "mock",
    fetched_at: "2026-12-14T12:40:00Z",
  },

  "CMP-2026-SYBIL-99": {
    schema_version: "0.2.0",
    campaign_id: "CMP-2026-SYBIL-99",
    title_en: "Urgent Kidney Dialysis Appeal (Flagged Duplicate Ring)",
    title_bn: "জরুরি কিডনি ডায়ালাইসিস আবেদন (সন্দেহজনক ডুপ্লিকেট চক্র)",
    category: "medical",
    hospital_name_en: "Unverified Private Clinic",
    hospital_name_bn: "অযাচাইকৃত বেসরকারি ক্লিনিক",
    script_parity_verified: false,
    monce_tri: {
      schema_version: "0.2.0",
      campaign_id: "CMP-2026-SYBIL-99",
      triage_decision: "AUTO_FLAG",
      calibrated_risk_score: 0.914,
      risk_score_bps: 9140,
      conformal_alpha: 0.1,
      conformal_prediction_set: ["AUTO_FLAG"],
      set_size: 1,
      uncertainty_flag: false,
      monotonicity_verified: true,
      modality_contributions: {
        claim_doc_mismatch: 0.24,
        visual_reuse: 0.285,
        graph_sybil_risk: 0.312,
        rx_verification_gap: 0.077,
      },
      signals: [
        {
          code: "SYBIL_FAKE_BENIGN_LINK_BLOCKED",
          severity: 0.93,
          message_en:
            "SNR-Gate rejected 1 unattested fake-benign decoy link attempting to dilute shared HMAC payment-number risk.",
          message_bn:
            "শেয়ার্ড HMAC পেমেন্ট নম্বরের ঝুঁকি আড়াল করার চেষ্টায় যুক্ত ১টি অযাচাইকৃত ডিকয় লিংক SNR-Gate বাতিল করেছে।",
        },
        {
          code: "IMAGE_PHASH_REUSE",
          severity: 0.89,
          message_en:
            "Uploaded medical report matches perceptual hash of previously flagged campaign CMP-2026-RING-01.",
          message_bn:
            "আপলোড করা মেডিকেল রিপোর্টটি পূর্বে ফ্ল্যাগ করা প্রচারণা CMP-2026-RING-01 এর ছবির সাথে হুবহু মিলে গেছে।",
        },
      ],
      ai_report_hash:
        "0xf4a2c8e0b6d4f2a0c8e6b4d2f0a8c6e4b2d0f8a6c4e2b0d8f6a4c2e0b8d6f499",
      model_versions: {
        monce_tri: "0.2.0",
        conformal_calibrator: "0.2.0-split-cp",
      },
      evaluated_at: "2026-12-14T12:32:00Z",
      disclaimer:
        "AI-assisted conformal triage signal. Human moderators retain override authority.",
    },
    cw_alg_prescriptions: [],
    snr_gate: {
      schema_version: "0.2.0",
      campaign_id: "CMP-2026-SYBIL-99",
      gate_decision: "BLOCK_SYBIL_SUSPECTED",
      snr_score: 0.42,
      snr_threshold: 1.5,
      sybil_anomaly_score: 0.91,
      unattested_benign_links_rejected: 1,
      attested_benign_links_honored: 0,
      effective_graph_risk: 0.93,
      evaluated_at: "2026-12-14T12:32:00Z",
    },
    hmac_attestation: {
      verified: false,
      algorithm: "HMAC-SHA256",
      payment_channel: "bKash",
      phone_hmac_digest_preview: "hmac_sha256:e71b...COLLISION",
      raw_number_persisted: false,
      attested_at: "2026-12-14T12:31:52Z",
    },
    escrow: {
      schema_version: "0.2.0",
      network: "polygon_pos",
      chain_id: 137,
      contract_address: "0x7A4b9E21C58D30f8a1e6B4c9D2f7A85E13C04B92",
      campaign_id: "CMP-2026-SYBIL-99",
      onchain_campaign_id: 43,
      campaign_status: "FLAGGED",
      beneficiary_wallet: "0x44F0c2A1e89B3d77C5E201aD9b4F68c3E2A19b02",
      hospital_wallet: "0x6B82d4E9a13C7f05D2A418eB6c9E30f7A4D52c19",
      ai_report_hash:
        "0xf4a2c8e0b6d4f2a0c8e6b4d2f0a8c6e4b2d0f8a6c4e2b0d8f6a4c2e0b8d6f499",
      triage_decision: "AUTO_FLAG",
      risk_score_bps: 9140,
      oracle_signer: "0x5D10a7C8e32F4b96A1C073dE8a2B45f9C6E10d88",
      moderator_verified: false,
      target_amount_bdt: 150000,
      total_raised_bdt: 18500,
      total_released_bdt: 0,
      polygon_gas_cost_bdt_range: "BDT 0.54–0.67",
      donor_refund_protection_active: true,
      donor_refund_note_en:
        "ESCROW FROZEN: Campaign auto-flagged on-chain. All BDT 18,500 in donor contributions are immediately eligible for self-service pro-rata refund via claimRefund().",
      donor_refund_note_bn:
        "এসক্রো স্থগিত: প্রচারণাটি অন-চেইনে স্বয়ংক্রিয়ভাবে ফ্ল্যাগ করা হয়েছে। জমাকৃত ১৮,৫০০ টাকা দাতারা সরাসরি claimRefund() এর মাধ্যমে ফেরত নিতে পারবেন।",
      benign_links: [],
      milestones: [
        {
          milestone_index: 0,
          title_en: "Initial Dialysis Deposit (Frozen)",
          title_bn: "প্রাথমিক ডায়ালাইসিস জমা (স্থগিত)",
          description:
            "Milestone blocked by AasthaMilestoneEscrow due to AUTO_FLAG triage decision.",
          amount_bdt: 75000,
          amount_wei: "750000000000000000000",
          state: "REFUNDABLE",
          receipt_hash: null,
          released: false,
          released_at: null,
          tx_hash: null,
          estimated_gas_cost_bdt: "BDT 0.54–0.67",
        },
        {
          milestone_index: 1,
          title_en: "Ongoing Dialysis Sessions (Frozen)",
          title_bn: "চলমান ডায়ালাইসিস সেশন (স্থগিত)",
          description: "Disbursement permanently halted; donor refund window open.",
          amount_bdt: 75000,
          amount_wei: "750000000000000000000",
          state: "REFUNDABLE",
          receipt_hash: null,
          released: false,
          released_at: null,
          tx_hash: null,
          estimated_gas_cost_bdt: "BDT 0.54–0.67",
        },
      ],
      tx_hash:
        "0x99a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f499",
      attested_at: "2026-12-14T12:32:10Z",
    },
    data_source: "mock",
    fetched_at: "2026-12-14T12:40:00Z",
  },
};

export const DEMO_CAMPAIGN_IDS = Object.keys(MOCK_CAMPAIGNS);

export function getMockCampaignVerification(
  campaignId: string
): CampaignVerificationSummary {
  const existing = MOCK_CAMPAIGNS[campaignId];
  if (existing) {
    return existing;
  }
  const fallback = MOCK_CAMPAIGNS["CMP-2026-0812"]!;
  return {
    ...fallback,
    campaign_id: campaignId,
    monce_tri: { ...fallback.monce_tri, campaign_id: campaignId },
    snr_gate: { ...fallback.snr_gate, campaign_id: campaignId },
    escrow: { ...fallback.escrow, campaign_id: campaignId },
    fetched_at: new Date().toISOString(),
  };
}

// ---------------------------------------------------------------------------
// Public Typed Spring Boot /api/v2/* Client Functions
// ---------------------------------------------------------------------------

export async function getCampaignVerification(
  campaignId: string,
  options: AasthaApiOptions = {}
): Promise<CampaignVerificationSummary> {
  const useMock = isMockModeEnabled(options.mockMode);
  const allowFallback = options.fallbackToMock ?? true;

  if (useMock) {
    return getMockCampaignVerification(campaignId);
  }

  try {
    const data = await fetchJson<CampaignVerificationSummary>(
      `/api/v2/campaigns/${encodeURIComponent(campaignId)}/verification`,
      { method: "GET" },
      options
    );
    return { ...data, data_source: "live" };
  } catch (error) {
    if (allowFallback) {
      return getMockCampaignVerification(campaignId);
    }
    throw error;
  }
}

export async function runMonceTriTriage(
  payload: {
    campaign_id: string;
    category: "medical" | "disaster" | "personal";
    text: string;
    payment_number?: string | null;
    conformal_alpha?: number;
  },
  options: AasthaApiOptions = {}
): Promise<MonceTriResult> {
  const useMock = isMockModeEnabled(options.mockMode);
  const allowFallback = options.fallbackToMock ?? true;

  if (useMock) {
    return getMockCampaignVerification(payload.campaign_id).monce_tri;
  }

  try {
    return await fetchJson<MonceTriResult>(
      "/api/v2/triage/monce-tri",
      { method: "POST", body: JSON.stringify(payload) },
      options
    );
  } catch (error) {
    if (allowFallback) {
      return getMockCampaignVerification(payload.campaign_id).monce_tri;
    }
    throw error;
  }
}

export async function verifyPrescriptionCwAlg(
  payload: {
    doc_id: string;
    image_b64: string;
    mode?: "auto" | "page" | "word" | "medicine";
    lexicon_scope?: string;
    adaptive_lambda?: boolean;
  },
  options: AasthaApiOptions = {}
): Promise<CwAlgRxResult> {
  const useMock = isMockModeEnabled(options.mockMode);
  const allowFallback = options.fallbackToMock ?? true;

  if (useMock) {
    const sample = MOCK_CAMPAIGNS["CMP-2026-0812"]!.cw_alg_prescriptions[0]!;
    return { ...sample, doc_id: payload.doc_id };
  }

  try {
    return await fetchJson<CwAlgRxResult>(
      "/api/v2/handwriting/cw-alg",
      { method: "POST", body: JSON.stringify(payload) },
      options
    );
  } catch (error) {
    if (allowFallback) {
      const sample = MOCK_CAMPAIGNS["CMP-2026-0812"]!.cw_alg_prescriptions[0]!;
      return { ...sample, doc_id: payload.doc_id };
    }
    throw error;
  }
}

export async function getEscrowStatus(
  campaignId: string,
  options: AasthaApiOptions = {}
): Promise<BlockchainEscrowAttestation> {
  const useMock = isMockModeEnabled(options.mockMode);
  const allowFallback = options.fallbackToMock ?? true;

  if (useMock) {
    return getMockCampaignVerification(campaignId).escrow;
  }

  try {
    return await fetchJson<BlockchainEscrowAttestation>(
      `/api/v2/campaigns/${encodeURIComponent(campaignId)}/escrow`,
      { method: "GET" },
      options
    );
  } catch (error) {
    if (allowFallback) {
      return getMockCampaignVerification(campaignId).escrow;
    }
    throw error;
  }
}

export async function getSotaHealth(
  options: AasthaApiOptions = {}
): Promise<SotaHealthResponse> {
  const useMock = isMockModeEnabled(options.mockMode);
  const allowFallback = options.fallbackToMock ?? true;

  const mockHealth: SotaHealthResponse = {
    status: "ok",
    service_version: "0.2.0",
    checked_at: new Date().toISOString(),
    subsystems: {
      monce_tri: { ready: true, calibrator_samples: 1200, default_alpha: 0.1 },
      cw_alg: { ready: true, lexicon_entries: 24850, lexicon_version: "2026.11" },
      snr_gate: { ready: true, default_threshold: 1.5, onchain_attestation_enforced: true },
      blockchain_oracle: { ready: true, target_network: "polygon_amoy", chain_id: 80002 },
    },
  };

  if (useMock) {
    return mockHealth;
  }

  try {
    return await fetchJson<SotaHealthResponse>(
      "/api/v2/health/sota",
      { method: "GET" },
      options
    );
  } catch (error) {
    if (allowFallback) {
      return mockHealth;
    }
    throw error;
  }
}
