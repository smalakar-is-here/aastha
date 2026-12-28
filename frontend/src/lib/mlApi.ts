import { requestJson } from "@/lib/campaignApi";
import type { MlAnalysisView, Outcome } from "@/types/mlAnalysis";

const path = (campaignId: string) =>
  `/campaigns/${encodeURIComponent(campaignId)}/analysis`;

export function fetchAnalysis(campaignId: string, token: string) {
  return requestJson<MlAnalysisView>(path(campaignId), {}, token);
}

/** Analyze the campaign (again). */
export function startAnalysis(campaignId: string, token: string) {
  return requestJson<MlAnalysisView>(
    path(campaignId),
    { method: "POST" },
    token
  );
}

/** What the verifier found out. It does not approve or reject the campaign. */
export function saveDecision(
  campaignId: string,
  outcome: Outcome,
  wrongSignals: string[],
  token: string
) {
  return requestJson<MlAnalysisView>(
    `${path(campaignId)}/decision`,
    {
      method: "PUT",
      body: JSON.stringify({ outcome, wrong_signals: wrongSignals }),
    },
    token
  );
}
