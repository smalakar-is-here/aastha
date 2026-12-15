export type CampaignCategory = "MEDICAL" | "DISASTER" | "EMERGENCY";

export type CampaignStatus =
  | "PENDING_VERIFICATION"
  | "APPROVED"
  | "REJECTED"
  | "COMPLETED";

export type PaymentMethod = "BKASH" | "NAGAD" | "CARD";

export type DonationStatus = "PENDING" | "COMPLETED" | "FAILED";

export interface EvidenceDocument {
  id: string;
  documentType: string;
  originalFileName: string;
  contentType: string;
  fileSizeBytes: number;
  sha256Hash: string;
  uploadedByName: string;
  uploadedAt: string;
  downloadPath: string;
  sensitive?: boolean;
}

export interface Campaign {
  id: string;
  title: string;
  summary: string;
  category: CampaignCategory;
  status: CampaignStatus;
  beneficiaryName: string;
  location: string;
  institutionName: string;
  urgencyNote: string | null;
  goalAmountBdt: number;
  raisedAmountBdt: number;
  disbursedAmountBdt: number;
  donorCount: number;
  coverImageUrl: string | null;
  fundraiserId: string;
  fundraiserName: string;
  verifiedByName: string | null;
  verifierNote: string | null;
  verifiedAt: string | null;
  createdAt: string;
  documents: EvidenceDocument[];
}

export interface CampaignListResponse {
  campaigns: Campaign[];
  total: number;
}

export interface CreateCampaignPayload {
  title: string;
  summary: string;
  category: CampaignCategory;
  beneficiaryName: string;
  location: string;
  institutionName: string;
  urgencyNote?: string;
  goalAmountBdt: number;
  coverImageUrl?: string;
}

export interface ReviewCampaignPayload {
  approved: boolean;
  note: string;
}

export interface AuditBlock {
  id: string;
  blockIndex: number;
  eventType: string;
  campaignId: string;
  actorEmail: string;
  actorRole: string;
  summary: string;
  payloadHash: string;
  previousHash: string;
  blockHash: string;
  createdAt: string;
}

export interface AuditChainResponse {
  valid: boolean;
  totalBlocks: number;
  message: string;
  blocks: AuditBlock[];
}

export interface InitiateDonationPayload {
  campaignId: string;
  amountBdt: number;
  paymentMethod: PaymentMethod;
  payerAccount?: string;
  anonymous?: boolean;
  donorMessage?: string;
}

export interface ConfirmDonationPayload {
  sandboxOtp: string;
}

export interface Donation {
  id: string;
  campaignId: string;
  campaignTitle: string;
  campaignLocation: string;
  institutionName: string;
  donorDisplayName: string;
  amountBdt: number;
  paymentMethod: PaymentMethod;
  status: DonationStatus;
  transactionId: string;
  receiptNumber: string;
  payerAccountMasked: string | null;
  anonymous: boolean;
  donorMessage: string | null;
  auditBlockHash: string | null;
  createdAt: string;
  paidAt: string | null;
}

export interface CreateDisbursementPayload {
  campaignId: string;
  recipientName: string;
  purpose: string;
  amountBdt: number;
  transferReference: string;
}

export interface Disbursement {
  id: string;
  campaignId: string;
  campaignTitle: string;
  recipientName: string;
  purpose: string;
  amountBdt: number;
  transferReference: string;
  hasReceiptFile: boolean;
  receiptOriginalFileName: string | null;
  receiptContentType: string | null;
  receiptSha256Hash: string | null;
  receiptPreviewPath: string | null;
  recordedByName: string;
  auditBlockHash: string | null;
  disbursedAt: string;
}

export interface AuditOverviewResponse {
  chainValid: boolean;
  totalBlocks: number;
  integrityMessage: string;
  totalApprovedCampaigns: number;
  totalRaisedBdt: number;
  totalDisbursedBdt: number;
  remainingEscrowBdt: number;
  totalDonationsCount: number;
  totalDisbursementsCount: number;
  blocks: AuditBlock[];
}