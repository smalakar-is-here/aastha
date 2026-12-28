// The browser gets this from Spring Boot (com.aastha.backend.ml), never from the ML service.
export type RiskLevel = "low_concern" | "review_required" | "high_concern";

export interface MlSignal {
  code: string; // e.g. HOSPITAL_MISMATCH
  severity: number; // 0 to 1
  message_en: string;
  message_bn: string;
  evidence: Record<string, unknown>;
}

export interface MlCaseMatch {
  campaign_id: string;
  score: number;
  relation:
    | "same_case_consistent"
    | "document_reuse"
    | "payment_shared"
    | "payment_redirect"
    | "similar_text";
  shared: string[];
  reasons: string[];
}

export interface MlAnalysis {
  campaign_id: string;
  risk_level: RiskLevel;
  risk_score: number; // 0 to 1; not the probability of fraud
  signals: MlSignal[];
  case_matches: MlCaseMatch[];
  model_versions: Record<string, string>;
  disclaimer: string; // show it next to the result
}

export type Outcome = "genuine" | "faulty" | "unsure";

/** GET /campaigns/{id}/analysis */
export interface MlAnalysisView {
  campaignId: string;
  state: "NONE" | "WAITING" | "RUNNING" | "DONE" | "FAILED";
  changedAt: string | null;
  error: string | null;
  result: MlAnalysis | null;
  decision: {
    outcome: Outcome;
    wrongSignals: string[];
    decidedBy: string;
    decidedAt: string;
  } | null;
}

export const RISK_LABEL: Record<RiskLevel, string> = {
  low_concern: "Low concern",
  review_required: "Needs review",
  high_concern: "High concern",
};
