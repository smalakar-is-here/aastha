import type { CampaignVerificationSummary } from "@/types/aastha-v020";
import { TriageBadge } from "@/components/TriageBadge";

export interface CampaignVerificationCardProps {
  summary: CampaignVerificationSummary;
}

const MODALITY_LABELS: Record<string, { en: string; bn: string }> = {
  claim_doc_mismatch: {
    en: "Claim–Document Consistency Gap",
    bn: "দাবি ও নথির অসামঞ্জস্য",
  },
  visual_reuse: {
    en: "Visual / Perceptual Hash Reuse",
    bn: "ছবি পুনরাবৃত্তি ঝুঁকি",
  },
  graph_sybil_risk: {
    en: "Cross-Case Sybil Graph Risk",
    bn: "ক্রস-কেস সিবিল গ্রাফ ঝুঁকি",
  },
  rx_verification_gap: {
    en: "Prescription Lexicon Gap",
    bn: "প্রেসক্রিপশন যাচাই ঘাটতি",
  },
};

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

function getRiskBarTone(score: number): string {
  if (score <= 0.25) return "bg-emerald-500";
  if (score <= 0.6) return "bg-amber-500";
  return "bg-rose-600";
}

export function CampaignVerificationCard({
  summary,
}: CampaignVerificationCardProps) {
  const { monce_tri, cw_alg_prescriptions, snr_gate, hmac_attestation } = summary;
  const riskPct = Math.min(100, Math.max(0, monce_tri.calibrated_risk_score * 100));

  return (
    <section
      aria-labelledby="campaign-verification-heading"
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      {/* Header */}
      <div className="flex flex-col gap-4 border-b border-slate-100 pb-5 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2 text-xs font-medium text-slate-500">
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-slate-700">
              {summary.campaign_id}
            </span>
            <span className="uppercase tracking-wider">{summary.category}</span>
            <span>·</span>
            <span>MONCE-Tri v{monce_tri.model_versions.monce_tri ?? "0.2.0"}</span>
          </div>
          <h2
            id="campaign-verification-heading"
            className="text-xl font-bold tracking-tight text-slate-900"
          >
            {summary.title_en}
          </h2>
          <p className="text-sm font-medium text-slate-600">{summary.title_bn}</p>
          <p className="text-xs text-slate-500">
            Hospital: <span className="font-medium text-slate-700">{summary.hospital_name_en}</span>{" "}
            <span className="text-slate-400">({summary.hospital_name_bn})</span>
          </p>
        </div>

        <TriageBadge
          decision={monce_tri.triage_decision}
          scriptMode="bilingual"
          scriptParityVerified={summary.script_parity_verified}
          sybilGateDecision={snr_gate.gate_decision}
          unattestedLinksRejected={snr_gate.unattested_benign_links_rejected}
          attestedLinksHonored={snr_gate.attested_benign_links_honored}
        />
      </div>

      {/* Monotonic Risk Score + Conformal Set + HMAC Privacy Row */}
      <div className="mt-5 grid gap-4 md:grid-cols-3">
        {/* Monotonic Risk Score */}
        <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-slate-600">
            <span>Monotonic Risk Score</span>
            <span className="font-mono text-slate-500">
              {monce_tri.risk_score_bps} bps
            </span>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-900">
              {formatPercent(monce_tri.calibrated_risk_score)}
            </span>
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                monce_tri.monotonicity_verified
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-rose-100 text-rose-800"
              }`}
            >
              {monce_tri.monotonicity_verified
                ? "Monotonicity Verified"
                : "Monotonicity Alert"}
            </span>
          </div>
          <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-200">
            <div
              className={`h-full rounded-full transition-all ${getRiskBarTone(
                monce_tri.calibrated_risk_score
              )}`}
              style={{ width: `${riskPct}%` }}
            />
          </div>
          <p className="mt-2 text-[11px] text-slate-500">
            Conformal set (α={monce_tri.conformal_alpha.toFixed(2)}):{" "}
            <span className="font-mono font-semibold text-slate-700">
              [{monce_tri.conformal_prediction_set.join(", ")}]
            </span>{" "}
            (size {monce_tri.set_size})
          </p>
        </div>

        {/* HMAC Payment Attestation */}
        <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-slate-600">
            <span>Payment HMAC Attestation</span>
            <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-600 ring-1 ring-slate-200">
              {hmac_attestation.algorithm}
            </span>
          </div>
          <div className="mt-2 flex items-center gap-2">
            <span
              className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                hmac_attestation.verified
                  ? "bg-emerald-100 text-emerald-900"
                  : "bg-rose-100 text-rose-900"
              }`}
            >
              {hmac_attestation.verified
                ? `Verified · ${hmac_attestation.payment_channel}`
                : `Collision Flag · ${hmac_attestation.payment_channel}`}
            </span>
          </div>
          <p className="mt-2.5 truncate font-mono text-xs text-slate-700">
            {hmac_attestation.phone_hmac_digest_preview}
          </p>
          <p className="mt-1.5 text-[11px] text-slate-500">
            Privacy invariant:{" "}
            <span className="font-semibold text-slate-700">
              Raw bKash/Nagad number never stored
            </span>
          </p>
        </div>

        {/* SNR-Gate Sybil Summary */}
        <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-slate-600">
            <span>SNR-Gate Graph Defense</span>
            <span className="font-mono text-slate-500">
              SNR {snr_gate.snr_score.toFixed(2)} / {snr_gate.snr_threshold.toFixed(1)}
            </span>
          </div>
          <div className="mt-2 text-lg font-bold text-slate-900">
            Graph Risk {formatPercent(snr_gate.effective_graph_risk)}
          </div>
          <div className="mt-2 flex flex-wrap gap-2 text-[11px]">
            <span className="rounded bg-white px-2 py-0.5 text-slate-700 ring-1 ring-slate-200">
              Attested honored: <strong>{snr_gate.attested_benign_links_honored}</strong>
            </span>
            <span className="rounded bg-white px-2 py-0.5 text-slate-700 ring-1 ring-slate-200">
              Unattested rejected:{" "}
              <strong>{snr_gate.unattested_benign_links_rejected}</strong>
            </span>
          </div>
        </div>
      </div>

      {/* Modality Evidence Breakdown */}
      <div className="mt-6">
        <h3 className="text-sm font-semibold text-slate-900">
          Cross-Modal Evidence Breakdown · প্রমাণ বিশ্লেষণ
        </h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {Object.entries(monce_tri.modality_contributions).map(([key, value]) => {
            const label = MODALITY_LABELS[key] ?? { en: key, bn: "" };
            const barWidth = Math.min(100, Math.max(2, value * 100));
            return (
              <div
                key={key}
                className="rounded-lg border border-slate-100 bg-slate-50/50 p-3"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-700">
                    {label.en}
                    {label.bn ? (
                      <span className="ml-1 text-slate-400">({label.bn})</span>
                    ) : null}
                  </span>
                  <span className="font-mono font-semibold text-slate-800">
                    +{formatPercent(value)}
                  </span>
                </div>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className={`h-full rounded-full ${getRiskBarTone(value * 2.5)}`}
                    style={{ width: `${barWidth}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>

        {/* Bilingual Verification Signals */}
        {monce_tri.signals.length > 0 && (
          <ul className="mt-4 space-y-2">
            {monce_tri.signals.map((signal) => (
              <li
                key={signal.code}
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2.5 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-slate-800">
                    {signal.code}
                  </span>
                  <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600">
                    severity {signal.severity.toFixed(2)}
                  </span>
                </div>
                <p className="mt-1 text-slate-700">{signal.message_en}</p>
                <p className="mt-0.5 text-slate-500">{signal.message_bn}</p>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* CW-ALG Prescription Verification Badges */}
      <div className="mt-6 border-t border-slate-100 pt-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">
            CW-ALG Prescription Verification (DGDA Bangladesh Lexicon)
          </h3>
          <span className="text-xs text-slate-500">
            Confidence-Weighted Adaptive Lexicon-Guided OCR
          </span>
        </div>

        {cw_alg_prescriptions.length === 0 ? (
          <p className="mt-3 rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-500">
            No verified handwritten prescription attached for this campaign.
          </p>
        ) : (
          <div className="mt-3 space-y-3">
            {cw_alg_prescriptions.map((rx) => (
              <div
                key={rx.doc_id}
                className="rounded-xl border border-slate-200 bg-slate-50/60 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-white px-2 py-0.5 font-mono font-semibold text-slate-800 ring-1 ring-slate-200">
                      {rx.doc_id}
                    </span>
                    <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 font-semibold text-indigo-800 ring-1 ring-indigo-200">
                      Confidence {formatPercent(rx.overall_confidence)}
                    </span>
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-mono text-slate-700">
                      λ={rx.adaptive_lexicon_weight.toFixed(2)}
                    </span>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 font-semibold ${
                      rx.requires_pharmacist_review
                        ? "bg-amber-100 text-amber-900"
                        : "bg-emerald-100 text-emerald-900"
                    }`}
                  >
                    {rx.requires_pharmacist_review
                      ? "Pharmacist Review Requested"
                      : "DGDA Lexicon Verified"}
                  </span>
                </div>

                <div className="mt-3 flex flex-wrap gap-2">
                  {rx.medicines.map((med) => (
                    <div
                      key={`${rx.doc_id}-${med.brand_name}-${med.strength ?? ""}`}
                      className="inline-flex flex-col rounded-lg border border-emerald-200 bg-white px-3 py-2 text-xs shadow-2xs"
                    >
                      <div className="flex items-center gap-1.5">
                        <span className="font-semibold text-slate-900">
                          {med.brand_name}
                        </span>
                        {med.strength && (
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                            {med.strength}
                          </span>
                        )}
                        <span className="rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-800">
                          CW-ALG {formatPercent(med.cw_alg_score)}
                        </span>
                      </div>
                      <span className="mt-0.5 text-[11px] text-slate-500">
                        {med.generic_name ?? "Generic N/A"}
                        {med.regimen ? ` · ${med.regimen}` : ""}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Footer Disclaimer */}
      <p className="mt-5 border-t border-slate-100 pt-3 text-[11px] text-slate-500">
        {monce_tri.disclaimer}
      </p>
    </section>
  );
}
