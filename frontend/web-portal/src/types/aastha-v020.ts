/**
 * Project AASTHA v0.2.0 — Strict TypeScript Contracts
 * Aligned 1:1 with:
 *   - integration/schemas/monce_tri_triage.schema.json
 *   - integration/schemas/cw_alg_rx.schema.json
 *   - integration/schemas/blockchain_attestation.schema.json
 *   - blockchain/contracts/AasthaMilestoneEscrow.sol
 */

export type SchemaVersionV020 = "0.2.0";

export type TriageDecision = "AUTO_APPROVE" | "HUMAN_REVIEW" | "AUTO_FLAG";

export type OnChainTriageDecision = "PENDING" | TriageDecision;

export type CampaignCategory = "medical" | "disaster" | "personal";

export type CampaignStatus = "ACTIVE" | "COMPLETED" | "FLAGGED" | "CANCELLED";

export type BlockchainNetwork =
  | "polygon_pos"
  | "polygon_amoy"
  | "arbitrum_one"
  | "hyperledger_fabric"
  | "hardhat_local";

export type ScriptParityMode = "bilingual" | "en" | "bn";

export type Bytes32Hex = `0x${string}`;
export type EvmAddress = `0x${string}`;

export interface VerificationSignal {
  code: string;
  severity: number;
  message_en: string;
  message_bn: string;
  evidence?: Record<string, unknown>;
}

export interface ModalityContributions {
  claim_doc_mismatch: number;
  visual_reuse: number;
  graph_sybil_risk: number;
  rx_verification_gap: number;
  [key: string]: number;
}

/**
 * MONCE-Tri (Monotonic Cross-Modal Conformal Triage) response contract.
 */
export interface MonceTriResult {
  schema_version: SchemaVersionV020;
  campaign_id: string;
  triage_decision: TriageDecision;
  calibrated_risk_score: number;
  risk_score_bps: number;
  conformal_alpha: number;
  conformal_prediction_set: TriageDecision[];
  set_size: 1 | 2 | 3;
  uncertainty_flag: boolean;
  monotonicity_verified: boolean;
  modality_contributions: ModalityContributions;
  signals: VerificationSignal[];
  ai_report_hash: Bytes32Hex;
  model_versions: Record<string, string>;
  evaluated_at: string;
  disclaimer: string;
}

export type BoundingBox = [number, number, number, number] | null;

export interface CwAlgMedicineEntry {
  brand_name: string;
  generic_name: string | null;
  dosage_form: string | null;
  strength: string | null;
  regimen: string | null;
  ocr_confidence: number;
  lexicon_similarity: number;
  cw_alg_score: number;
  box?: BoundingBox;
}

export interface CwAlgWordEntry {
  text: string;
  ocr_confidence: number;
  lexicon_match: string | null;
  cw_alg_score: number;
  box?: BoundingBox;
}

/**
 * CW-ALG (Confidence-Weighted Adaptive Lexicon-Guided) prescription OCR contract.
 */
export interface CwAlgRxResult {
  schema_version: SchemaVersionV020;
  doc_id: string;
  mode: "auto" | "page" | "word" | "medicine";
  raw_ocr_text: string;
  normalized_text: string;
  overall_confidence: number;
  adaptive_lexicon_weight: number;
  requires_pharmacist_review: boolean;
  medicines: CwAlgMedicineEntry[];
  words: CwAlgWordEntry[];
  model_versions: Record<string, string>;
  evaluated_at: string;
  disclaimer: string;
}

export type SnrGateDecision =
  | "PASS_SYBIL_CLEAR"
  | "REVIEW_MODERATOR_ATTESTATION"
  | "BLOCK_SYBIL_SUSPECTED";

export interface SnrGateSummary {
  schema_version: SchemaVersionV020;
  campaign_id: string;
  gate_decision: SnrGateDecision;
  snr_score: number;
  snr_threshold: number;
  sybil_anomaly_score: number;
  unattested_benign_links_rejected: number;
  attested_benign_links_honored: number;
  effective_graph_risk: number;
  evaluated_at: string;
}

export interface HmacAttestationStatus {
  verified: boolean;
  algorithm: "HMAC-SHA256";
  payment_channel: "bKash" | "Nagad" | "Rocket" | "Bank";
  phone_hmac_digest_preview: string;
  raw_number_persisted: false;
  attested_at: string;
}

export type MilestoneReleaseState =
  | "RELEASED"
  | "READY_FOR_RELEASE"
  | "LOCKED_IN_ESCROW"
  | "REFUNDABLE";

/**
 * Milestone escrow entry aligned with AasthaMilestoneEscrow.sol & MilestoneReceipt.
 */
export interface EscrowMilestone {
  milestone_index: number;
  title_en: string;
  title_bn: string;
  description: string;
  amount_bdt: number;
  amount_wei: string;
  state: MilestoneReleaseState;
  receipt_hash: Bytes32Hex | null;
  released: boolean;
  released_at: string | null;
  tx_hash: Bytes32Hex | null;
  estimated_gas_cost_bdt: string;
}

export interface AttestedBenignLink {
  link_pair_hash: Bytes32Hex;
  evidence_hash: Bytes32Hex;
  moderator_wallet: EvmAddress;
  active: boolean;
}

export interface BlockchainEscrowAttestation {
  schema_version: SchemaVersionV020;
  network: BlockchainNetwork;
  chain_id: number;
  contract_address: EvmAddress;
  campaign_id: string;
  onchain_campaign_id: number;
  campaign_status: CampaignStatus;
  beneficiary_wallet: EvmAddress;
  hospital_wallet: EvmAddress;
  ai_report_hash: Bytes32Hex;
  triage_decision: OnChainTriageDecision;
  risk_score_bps: number;
  oracle_signer: EvmAddress;
  moderator_verified: boolean;
  target_amount_bdt: number;
  total_raised_bdt: number;
  total_released_bdt: number;
  polygon_gas_cost_bdt_range: string;
  donor_refund_protection_active: boolean;
  donor_refund_note_en: string;
  donor_refund_note_bn: string;
  benign_links: AttestedBenignLink[];
  milestones: EscrowMilestone[];
  tx_hash: Bytes32Hex | null;
  attested_at: string;
}

/**
 * Top-level Spring Boot /api/v2/campaigns/{id}/verification response contract.
 */
export interface CampaignVerificationSummary {
  schema_version: SchemaVersionV020;
  campaign_id: string;
  title_en: string;
  title_bn: string;
  category: CampaignCategory;
  hospital_name_en: string;
  hospital_name_bn: string;
  script_parity_verified: boolean;
  monce_tri: MonceTriResult;
  cw_alg_prescriptions: CwAlgRxResult[];
  snr_gate: SnrGateSummary;
  hmac_attestation: HmacAttestationStatus;
  escrow: BlockchainEscrowAttestation;
  data_source: "live" | "mock";
  fetched_at: string;
}

export interface SotaHealthResponse {
  status: "ok" | "degraded";
  service_version: SchemaVersionV020;
  checked_at: string;
  subsystems: {
    monce_tri: { ready: boolean; calibrator_samples: number; default_alpha: number };
    cw_alg: { ready: boolean; lexicon_entries: number; lexicon_version: string };
    snr_gate: { ready: boolean; default_threshold: number; onchain_attestation_enforced: boolean };
    blockchain_oracle: { ready: boolean; target_network: BlockchainNetwork; chain_id: number };
  };
}
