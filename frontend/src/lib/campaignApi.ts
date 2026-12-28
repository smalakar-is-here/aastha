import { ApiClientError } from "@/lib/api";
import type { ApiErrorBody } from "@/types/auth";
import type {
  AuditChainResponse,
  AuditOverviewResponse,
  Campaign,
  CampaignCategory,
  CampaignListResponse,
  ConfirmDonationPayload,
  CreateCampaignPayload,
  CreateDisbursementPayload,
  Disbursement,
  Donation,
  EvidenceDocument,
  InitiateDonationPayload,
  PaymentMethod,
  ReviewCampaignPayload,
} from "@/types/campaign";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080/api/v1";

const API_ORIGIN = API_BASE_URL.replace(/\/api\/v1\/?$/, "");

interface EvidencePreviewPayload {
  originalFileName: string;
  contentType: string;
  fileSizeBytes: number;
  base64Data: string;
}

export async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (
    !headers.has("Content-Type") &&
    options.body &&
    !(options.body instanceof FormData)
  ) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiClientError(
      0,
      "Unable to reach the Aastha server. Please check that the backend is running."
    );
  }

  const text = await response.text();
  const data = text ? (JSON.parse(text) as unknown) : null;

  if (!response.ok) {
    const err = (data ?? {}) as ApiErrorBody;
    throw new ApiClientError(
      response.status,
      err.message || "Request failed. Please try again.",
      err.fieldErrors ?? null
    );
  }

  return data as T;
}

export function resolveMediaUrl(
  url: string | null | undefined,
  category?: CampaignCategory
): string {
  if (url && url.trim()) {
    if (url.startsWith("http://") || url.startsWith("https://")) {
      return url;
    }
    if (url.startsWith("/api/")) {
      return `${API_ORIGIN}${url}`;
    }
    return url;
  }

  switch (category) {
    case "DISASTER":
      return "/images/flood-feni.jpg";
    case "EMERGENCY":
      return "/images/family-chattogram.jpg";
    default:
      return "/images/medical-dhaka.jpg";
  }
}

export function fetchApprovedCampaigns(params?: {
  category?: CampaignCategory | "ALL";
  q?: string;
}): Promise<CampaignListResponse> {
  const search = new URLSearchParams();
  if (params?.category && params.category !== "ALL") {
    search.set("category", params.category);
  }
  if (params?.q && params.q.trim()) {
    search.set("q", params.q.trim());
  }
  const suffix = search.toString() ? `?${search.toString()}` : "";
  return requestJson<CampaignListResponse>(`/campaigns${suffix}`, {
    method: "GET",
  });
}

export function fetchMyCampaigns(token: string): Promise<CampaignListResponse> {
  return requestJson<CampaignListResponse>(
    "/campaigns/my",
    { method: "GET" },
    token
  );
}

export function fetchPendingCampaigns(
  token: string
): Promise<CampaignListResponse> {
  return requestJson<CampaignListResponse>(
    "/campaigns/pending",
    { method: "GET" },
    token
  );
}

export function fetchAllCampaignsForStaff(
  token: string
): Promise<CampaignListResponse> {
  return requestJson<CampaignListResponse>(
    "/campaigns/all",
    { method: "GET" },
    token
  );
}

export function createCampaign(
  payload: CreateCampaignPayload,
  token: string
): Promise<Campaign> {
  return requestJson<Campaign>(
    "/campaigns",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    token
  );
}

export function uploadCampaignCover(
  campaignId: string,
  file: File,
  token: string
): Promise<Campaign> {
  const formData = new FormData();
  formData.append("file", file);

  return requestJson<Campaign>(
    `/campaigns/${campaignId}/cover`,
    {
      method: "POST",
      body: formData,
    },
    token
  );
}

export function uploadCampaignEvidence(
  campaignId: string,
  file: File,
  documentType: string,
  token: string
): Promise<EvidenceDocument> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("documentType", documentType);

  return requestJson<EvidenceDocument>(
    `/campaigns/${campaignId}/evidence`,
    {
      method: "POST",
      body: formData,
    },
    token
  );
}

export function reviewCampaign(
  campaignId: string,
  payload: ReviewCampaignPayload,
  token: string
): Promise<Campaign> {
  return requestJson<Campaign>(
    `/campaigns/${campaignId}/review`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    token
  );
}

// --- Step 8: Donations, Receipts, Disbursements & Public Audit ---

export function initiateDonation(
  payload: InitiateDonationPayload,
  token: string
): Promise<Donation> {
  return requestJson<Donation>(
    "/donations/initiate",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    token
  );
}

export function confirmDonation(
  donationId: string,
  payload: ConfirmDonationPayload,
  token: string
): Promise<Donation> {
  return requestJson<Donation>(
    `/donations/${donationId}/confirm`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    token
  );
}

export function fetchMyDonations(token: string): Promise<Donation[]> {
  return requestJson<Donation[]>("/donations/my", { method: "GET" }, token);
}

export function fetchCampaignDonations(
  campaignId: string
): Promise<Donation[]> {
  return requestJson<Donation[]>(`/donations/campaign/${campaignId}`, {
    method: "GET",
  });
}

export function lookupDonationReceipt(
  receiptNumber: string
): Promise<Donation> {
  return requestJson<Donation>(
    `/donations/receipt/${encodeURIComponent(receiptNumber.trim())}`,
    { method: "GET" }
  );
}

export function recordDisbursement(
  payload: CreateDisbursementPayload,
  token: string
): Promise<Disbursement> {
  return requestJson<Disbursement>(
    "/disbursements",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    token
  );
}

export function attachDisbursementReceipt(
  disbursementId: string,
  file: File,
  token: string
): Promise<Disbursement> {
  const formData = new FormData();
  formData.append("file", file);

  return requestJson<Disbursement>(
    `/disbursements/${disbursementId}/receipt`,
    {
      method: "POST",
      body: formData,
    },
    token
  );
}

export function fetchAllDisbursements(): Promise<Disbursement[]> {
  return requestJson<Disbursement[]>("/disbursements", { method: "GET" });
}

export function fetchCampaignDisbursements(
  campaignId: string
): Promise<Disbursement[]> {
  return requestJson<Disbursement[]>(`/disbursements/campaign/${campaignId}`, {
    method: "GET",
  });
}

export function fetchFullAuditChain(): Promise<AuditChainResponse> {
  return requestJson<AuditChainResponse>("/audit/chain", { method: "GET" });
}

export function fetchCampaignAuditTrail(
  campaignId: string
): Promise<AuditChainResponse> {
  return requestJson<AuditChainResponse>(`/audit/campaign/${campaignId}`, {
    method: "GET",
  });
}

export function fetchPublicAuditOverview(): Promise<AuditOverviewResponse> {
  return requestJson<AuditOverviewResponse>("/audit/overview", {
    method: "GET",
  });
}

export function disbursementToPreviewDocument(
  disbursement: Disbursement
): EvidenceDocument | null {
  if (!disbursement.hasReceiptFile || !disbursement.receiptPreviewPath) {
    return null;
  }
  return {
    id: disbursement.id,
    documentType: "PAID_HOSPITAL_OR_RELIEF_RECEIPT",
    originalFileName:
      disbursement.receiptOriginalFileName || "Verified Paid Receipt",
    contentType: disbursement.receiptContentType || "application/pdf",
    fileSizeBytes: 0,
    sha256Hash: disbursement.receiptSha256Hash || "",
    uploadedByName: disbursement.recordedByName,
    uploadedAt: disbursement.disbursedAt,
    downloadPath: disbursement.receiptPreviewPath,
  };
}

export async function fetchEvidenceBlob(
  documentPath: string,
  token?: string | null
): Promise<{ blobUrl: string; contentType: string }> {
  const previewPath = documentPath.replace(/\/(view|download)$/, "/preview");

  const headers = new Headers();
  headers.set("Accept", "application/json");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(`${API_ORIGIN}${previewPath}`, {
      method: "GET",
      headers,
    });
  } catch {
    throw new ApiClientError(
      0,
      "Unable to reach the Aastha server. Please check that Spring Boot is running."
    );
  }

  const text = await response.text();
  const data = text ? (JSON.parse(text) as unknown) : null;

  if (!response.ok) {
    const err = (data ?? {}) as ApiErrorBody;
    throw new ApiClientError(
      response.status,
      err.message || "Unable to open this document."
    );
  }

  const payload = data as EvidencePreviewPayload;
  const binaryString = window.atob(payload.base64Data);
  const bytes = new Uint8Array(binaryString.length);
  for (let i = 0; i < binaryString.length; i++) {
    bytes[i] = binaryString.charCodeAt(i);
  }

  const contentType = payload.contentType || "application/octet-stream";
  const blob = new Blob([bytes], { type: contentType });
  return {
    blobUrl: URL.createObjectURL(blob),
    contentType,
  };
}

export function formatBdt(amount: number): string {
  return "৳" + Math.round(amount).toLocaleString("en-IN");
}

export function getCategoryLabel(category: CampaignCategory): string {
  switch (category) {
    case "MEDICAL":
      return "Medical Care";
    case "DISASTER":
      return "Flood & Disaster";
    case "EMERGENCY":
      return "Personal Emergency";
  }
}

export function getPaymentMethodLabel(method: PaymentMethod): string {
  switch (method) {
    case "BKASH":
      return "bKash";
    case "NAGAD":
      return "Nagad";
    case "CARD":
      return "SSLCommerz Card";
  }
}

export function formatFileSize(bytes: number): string {
  if (bytes <= 0) return "Verified Receipt";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}