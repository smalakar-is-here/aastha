"use client";

import { useEffect, useMemo, useState } from "react";
import type {
  CampaignVerificationSummary,
  ScriptParityMode,
  TriageDecision,
} from "@/types/aastha-v020";
import { TriageBadge } from "@/components/TriageBadge";

export type FeatureDirection = "fraud_driver" | "benign_discount";

export interface CounterfactualFeatureContribution {
  id: string;
  label_en: string;
  label_bn: string;
  /** Positive value (+delta) increases risk; negative value (-delta) is a verified benign discount. */
  delta_risk: number;
  direction: FeatureDirection;
  verified_source?: string;
  explanation_en: string;
  explanation_bn: string;
}

export type RecoursePriority = "HIGH" | "MEDIUM" | "RECOMMENDED";

export interface CounterfactualRecourseStep {
  id: string;
  priority: RecoursePriority;
  title_en: string;
  title_bn: string;
  instruction_en: string;
  instruction_bn: string;
  required_artifact_en: string;
  required_artifact_bn: string;
  /** Expected monotonic risk reduction (positive fraction, e.g. 0.14 = -14.0%). */
  expected_risk_reduction: number;
  linked_feature_id: string;
}

export interface AppealRecoursePayload {
  campaign_id: string;
  completed_step_ids: string[];
  projected_risk_score: number;
  projected_decision: TriageDecision;
}

export interface CounterfactualExplanationDrawerProps {
  open: boolean;
  onClose: () => void;
  summary: CampaignVerificationSummary | null;
  /** Optional explicit per-feature contributions; auto-derived from summary when omitted. */
  contributions?: CounterfactualFeatureContribution[];
  /** Optional explicit recourse steps; auto-synthesized from summary when omitted. */
  recourseSteps?: CounterfactualRecourseStep[];
  /** Risk threshold below which a campaign qualifies for AUTO_APPROVE (default 0.25). */
  autoApproveThreshold?: number;
  /** Risk threshold below which a campaign drops from AUTO_FLAG to HUMAN_REVIEW (default 0.60). */
  humanReviewThreshold?: number;
  /** Initial language display mode. */
  initialScriptMode?: ScriptParityMode;
  /** Optional callback when an appealing campaigner submits their completed recourse checklist. */
  onSubmitAppeal?: (payload: AppealRecoursePayload) => Promise<void> | void;
}

const FEATURE_META: Record<
  string,
  { en: string; bn: string; descEn: string; descBn: string }
> = {
  claim_doc_mismatch: {
    en: "Claim–Document Consistency Gap",
    bn: "দাবি ও নথির অসামঞ্জস্য",
    descEn: "Discrepancy between requested BDT amount or diagnosis narrative and attached hospital documents.",
    descBn: "আবেদিত টাকার পরিমাণ বা রোগের বিবরণের সাথে হাসপাতালের নথির অমিল।",
  },
  visual_reuse: {
    en: "Visual / Perceptual Hash Reuse",
    bn: "ছবি পুনরাবৃত্তি ঝুঁকি",
    descEn: "Perceptual hash overlap detected against previously submitted campaign imagery.",
    descBn: "পূর্বে জমা দেওয়া অন্য প্রচারণার ছবির সাথে পারসেপচুয়াল হ্যাশ মিল পাওয়া গেছে।",
  },
  graph_sybil_risk: {
    en: "Cross-Case Sybil Graph Risk",
    bn: "ক্রস-কেস সিবিল গ্রাফ ঝুঁকি",
    descEn: "Shared HMAC payment digest or unattested peer-campaign linkage flagged by SNR-Gate.",
    descBn: "শেয়ার্ড HMAC পেমেন্ট ডাইজেস্ট বা অযাচাইকৃত লিংকের কারণে SNR-Gate ঝুঁকি চিহ্নিত করেছে।",
  },
  rx_verification_gap: {
    en: "Prescription Lexicon Gap",
    bn: "প্রেসক্রিপশন যাচাই ঘাটতি",
    descEn: "Low-contrast handwritten prescription lines or missing DGDA medicine verification.",
    descBn: "অস্পষ্ট হাতে লেখা প্রেসক্রিপশন বা DGDA ওষুধের তালিকা যাচাই অসম্পূর্ণ।",
  },
};

function deriveContributions(
  summary: CampaignVerificationSummary
): CounterfactualFeatureContribution[] {
  const { monce_tri, snr_gate, cw_alg_prescriptions, hmac_attestation } = summary;
  const items: CounterfactualFeatureContribution[] = [];

  // Positive fraud drivers from MONCE-Tri modality contributions
  for (const [key, rawValue] of Object.entries(monce_tri.modality_contributions)) {
    const value = Math.max(0, rawValue);
    if (value <= 0) continue;
    const meta = FEATURE_META[key] ?? {
      en: key.replace(/_/g, " "),
      bn: key,
      descEn: "Positive monotonic risk factor from cross-modal triage.",
      descBn: "ক্রস-মোডাল ট্রায়াজ থেকে প্রাপ্ত ঝুঁকির উপাদান।",
    };
    items.push({
      id: key,
      label_en: meta.en,
      label_bn: meta.bn,
      delta_risk: value,
      direction: "fraud_driver",
      verified_source: "MONCE-Tri",
      explanation_en: meta.descEn,
      explanation_bn: meta.descBn,
    });
  }

  // Verified benign discounts (negative monotonic deltas)
  if (snr_gate.attested_benign_links_honored > 0) {
    const discount = Math.min(0.18, snr_gate.attested_benign_links_honored * 0.09);
    items.push({
      id: "verified_benign_link_discount",
      label_en: "Moderator-Attested Benign Link Discount",
      label_bn: "মডারেটর-যাচাইকৃত নিরাপদ লিংক ছাড়",
      delta_risk: -discount,
      direction: "benign_discount",
      verified_source: "SNR-Gate + On-Chain Attestation",
      explanation_en: `${snr_gate.attested_benign_links_honored} cryptographic HMAC benign link(s) honored; prevents false Sybil penalty for family/hospital-shared wallets.`,
      explanation_bn: `${snr_gate.attested_benign_links_honored}টি ক্রিপ্টোগ্রাফিক HMAC নিরাপদ লিংক গৃহীত হয়েছে, যা পারিবারিক বা হাসপাতালের শেয়ার্ড নম্বরের ভুল ঝুঁকি কমায়।`,
    });
  }

  if (hmac_attestation.verified) {
    items.push({
      id: "hmac_payment_verified_discount",
      label_en: `Verified ${hmac_attestation.payment_channel} HMAC Digest`,
      label_bn: `যাচাইকৃত ${hmac_attestation.payment_channel} HMAC ডাইজেস্ট`,
      delta_risk: -0.045,
      direction: "benign_discount",
      verified_source: hmac_attestation.algorithm,
      explanation_en: "Payment channel passed collision-free HMAC-SHA256 verification without storing raw mobile numbers.",
      explanation_bn: "মূল মোবাইল নম্বর সংরক্ষণ না করেই পেমেন্ট চ্যানেলটি HMAC-SHA256 যাচাইয়ে উত্তীর্ণ হয়েছে।",
    });
  }

  if (summary.script_parity_verified) {
    items.push({
      id: "script_parity_discount",
      label_en: "Bangla / Latin Script Parity Verified",
      label_bn: "বাংলা ও ইংরেজি তথ্যের সামঞ্জস্য যাচাইকৃত",
      delta_risk: -0.035,
      direction: "benign_discount",
      verified_source: "Bilingual Parity Check",
      explanation_en: "Campaign title, hospital name, and requested amount are semantically consistent across Bangla and Latin scripts.",
      explanation_bn: "বাংলা এবং ইংরেজি উভয় ভাষায় প্রচারণার শিরোনাম, হাসপাতাল ও অর্থের পরিমাণ সামঞ্জস্যপূর্ণ।",
    });
  }

  const verifiedRx = cw_alg_prescriptions.find(
    (rx) => !rx.requires_pharmacist_review && rx.overall_confidence >= 0.85
  );
  if (verifiedRx) {
    items.push({
      id: "cw_alg_rx_discount",
      label_en: "DGDA Lexicon Prescription Match",
      label_bn: "DGDA ওষুধের তালিকা যাচাইকৃত",
      delta_risk: -0.06,
      direction: "benign_discount",
      verified_source: `CW-ALG (${verifiedRx.doc_id})`,
      explanation_en: `Prescription ${verifiedRx.doc_id} achieved ${(verifiedRx.overall_confidence * 100).toFixed(1)}% CW-ALG confidence against the Bangladesh DGDA lexicon.`,
      explanation_bn: `প্রেসক্রিপশন ${verifiedRx.doc_id} বাংলাদেশ DGDA তালিকার সাথে ${(verifiedRx.overall_confidence * 100).toFixed(1)}% আস্থায় মিলেছে।`,
    });
  }

  return items;
}

function deriveRecourseSteps(
  summary: CampaignVerificationSummary
): CounterfactualRecourseStep[] {
  const { monce_tri, snr_gate, cw_alg_prescriptions, hmac_attestation } = summary;
  const contrib = monce_tri.modality_contributions;
  const steps: CounterfactualRecourseStep[] = [];

  if (
    (contrib.graph_sybil_risk ?? 0) >= 0.08 ||
    snr_gate.unattested_benign_links_rejected > 0 ||
    !hmac_attestation.verified
  ) {
    steps.push({
      id: "recourse-hmac-benign-link",
      priority: "HIGH",
      title_en: "Request Moderator HMAC Benign-Link Attestation",
      title_bn: "মডারেটর HMAC নিরাপদ লিংক প্রত্যয়ন আবেদন করুন",
      instruction_en:
        "If this bKash/Nagad number is legitimately shared with a family member or hospital coordinator, submit a signed relationship or ward-coordinator letter so a moderator can issue an on-chain HMAC benign-link attestation.",
      instruction_bn:
        "এই bKash/Nagad নম্বরটি যদি পরিবারের সদস্য বা হাসপাতাল সমন্বয়কের সাথে বৈধভাবে শেয়ার করা হয়, তবে সম্পর্কের প্রমাণপত্র জমা দিন যাতে মডারেটর অন-চেইন HMAC প্রত্যয়ন দিতে পারেন।",
      required_artifact_en: "Signed hospital coordinator note or family NID linkage (hashed locally)",
      required_artifact_bn: "হাসপাতাল সমন্বয়কের স্বাক্ষরিত নোট বা পারিবারিক পরিচয় প্রমাণ",
      expected_risk_reduction: Math.min(0.28, Math.max(0.08, (contrib.graph_sybil_risk ?? 0.1) * 0.78)),
      linked_feature_id: "graph_sybil_risk",
    });
  }

  const needsRxClarification =
    (contrib.rx_verification_gap ?? 0) >= 0.06 ||
    cw_alg_prescriptions.length === 0 ||
    cw_alg_prescriptions.some((rx) => rx.requires_pharmacist_review);

  if (needsRxClarification) {
    steps.push({
      id: "recourse-rx-rescan",
      priority: "HIGH",
      title_en: "Upload High-Contrast Handwritten Prescription Scan",
      title_bn: "স্পষ্ট ও উচ্চ-কনট্রাস্ট প্রেসক্রিপশন ছবি আপলোড করুন",
      instruction_en:
        "Capture the full prescription page in bright, even lighting with doctor seal and DGDA medicine names clearly visible so CW-ALG OCR can verify dosages without pharmacist escalation.",
      instruction_bn:
        "পর্যাপ্ত আলোতে ডাক্তারের সিল ও ওষুধের নাম স্পষ্ট রেখে পুরো প্রেসক্রিপশনের ছবি তুলুন যাতে CW-ALG স্বয়ংক্রিয়ভাবে যাচাই করতে পারে।",
      required_artifact_en: "Full-page prescription photo (>= 1200px wide) with doctor BMDC stamp",
      required_artifact_bn: "ডাক্তারের BMDC সিলসহ সম্পূর্ণ প্রেসক্রিপশনের স্পষ্ট ছবি",
      expected_risk_reduction: Math.min(0.2, Math.max(0.06, (contrib.rx_verification_gap ?? 0.12) * 0.8)),
      linked_feature_id: "rx_verification_gap",
    });
  }

  if ((contrib.claim_doc_mismatch ?? 0) >= 0.08 || !summary.script_parity_verified) {
    steps.push({
      id: "recourse-claim-parity",
      priority: "MEDIUM",
      title_en: "Align Bangla & English Appeal Amount with Hospital Estimate",
      title_bn: "বাংলা ও ইংরেজি আবেদনের অর্থ হাসপাতালের বিলের সাথে মেলান",
      instruction_en:
        "Ensure the target BDT amount, patient diagnosis, and hospital name match identically in both Bangla and English descriptions, and attach the official itemized hospital cost estimate.",
      instruction_bn:
        "বাংলা ও ইংরেজি উভয় বিবরণে রোগের নাম, হাসপাতাল এবং আবেদিত টাকার পরিমাণ হুবহু এক রাখুন এবং হাসপাতালের আনুষ্ঠানিক ব্যয়ের তালিকা সংযুক্ত করুন।",
      required_artifact_en: "Itemized hospital cost estimate PDF/photo matching appeal BDT total",
      required_artifact_bn: "আবেদিত টাকার সাথে সামঞ্জস্যপূর্ণ হাসপাতালের ব্যয়ের প্রাক্কলন",
      expected_risk_reduction: Math.min(0.22, Math.max(0.07, (contrib.claim_doc_mismatch ?? 0.1) * 0.75)),
      linked_feature_id: "claim_doc_mismatch",
    });
  }

  if ((contrib.visual_reuse ?? 0) >= 0.08) {
    steps.push({
      id: "recourse-original-photo",
      priority: "HIGH",
      title_en: "Replace Reused Media with Original Timestamped Document",
      title_bn: "পুনরাবৃত্ত ছবির পরিবর্তে নতুন মূল নথির ছবি দিন",
      instruction_en:
        "Remove forwarded social-media screenshots that matched an earlier campaign's perceptual hash and upload an original photograph of the physical discharge summary or admission slip.",
      instruction_bn:
        "পূর্বের প্রচারণার সাথে মিলে যাওয়া ফরোয়ার্ডেড স্ক্রিনশট বাদ দিয়ে সরাসরি মূল ভর্তি স্লিপ বা মেডিকেল রিপোর্টের নতুন ছবি আপলোড করুন।",
      required_artifact_en: "Original camera photo of physical admission slip or lab report",
      required_artifact_bn: "ভর্তি স্লিপ বা ল্যাব রিপোর্টের সরাসরি ক্যামেরায় তোলা মূল ছবি",
      expected_risk_reduction: Math.min(0.26, Math.max(0.08, (contrib.visual_reuse ?? 0.15) * 0.85)),
      linked_feature_id: "visual_reuse",
    });
  }

  if (steps.length === 0) {
    steps.push({
      id: "recourse-milestone-invoice",
      priority: "RECOMMENDED",
      title_en: "Keep Hospital Milestone Receipts Ready for Escrow Release",
      title_bn: "এসক্রো অর্থ ছাড়ের জন্য হাসপাতালের রসিদ সংরক্ষণ করুন",
      instruction_en:
        "Your campaign currently shows low monotonic risk. Upload itemized hospital invoices at each treatment milestone to unlock direct escrow disbursement.",
      instruction_bn:
        "আপনার প্রচারণায় ঝুঁকি কম। প্রতিটি ধাপের হাসপাতালের রসিদ আপলোড করে সরাসরি এসক্রো অর্থ ছাড় নিশ্চিত করুন।",
      required_artifact_en: "Official hospital invoice for the upcoming escrow milestone",
      required_artifact_bn: "পরবর্তী ধাপের জন্য হাসপাতালের আনুষ্ঠানিক বিল রসিদ",
      expected_risk_reduction: 0.02,
      linked_feature_id: "claim_doc_mismatch",
    });
  }

  return steps;
}

function classifyProjectedDecision(
  score: number,
  autoApproveThreshold: number,
  humanReviewThreshold: number
): TriageDecision {
  if (score <= autoApproveThreshold) return "AUTO_APPROVE";
  if (score <= humanReviewThreshold) return "HUMAN_REVIEW";
  return "AUTO_FLAG";
}

function priorityStyle(priority: RecoursePriority): string {
  switch (priority) {
    case "HIGH":
      return "border-rose-200 bg-rose-50 text-rose-800";
    case "MEDIUM":
      return "border-amber-200 bg-amber-50 text-amber-800";
    case "RECOMMENDED":
      return "border-emerald-200 bg-emerald-50 text-emerald-800";
  }
}

export function CounterfactualExplanationDrawer({
  open,
  onClose,
  summary,
  contributions: customContributions,
  recourseSteps: customRecourseSteps,
  autoApproveThreshold = 0.25,
  humanReviewThreshold = 0.6,
  initialScriptMode = "bilingual",
  onSubmitAppeal,
}: CounterfactualExplanationDrawerProps) {
  const [scriptMode, setScriptMode] = useState<ScriptParityMode>(initialScriptMode);
  const [completedStepIds, setCompletedStepIds] = useState<Record<string, boolean>>({});
  const [submitting, setSubmitting] = useState(false);
  const [submittedNotice, setSubmittedNotice] = useState(false);

  // Reset local interactive simulation state when switching campaigns
  useEffect(() => {
    setCompletedStepIds({});
    setSubmittedNotice(false);
  }, [summary?.campaign_id]);

  // Close drawer on Escape key
  useEffect(() => {
    if (!open) return;
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, onClose]);

  const contributions = useMemo(() => {
    if (!summary) return [];
    return customContributions ?? deriveContributions(summary);
  }, [summary, customContributions]);

  const recourseSteps = useMemo(() => {
    if (!summary) return [];
    return customRecourseSteps ?? deriveRecourseSteps(summary);
  }, [summary, customRecourseSteps]);

  const { fraudDrivers, benignDiscounts, maxAbsDelta, totalFraudDelta, totalBenignDiscount } =
    useMemo(() => {
      const drivers = contributions
        .filter((c) => c.direction === "fraud_driver" || c.delta_risk > 0)
        .sort((a, b) => Math.abs(b.delta_risk) - Math.abs(a.delta_risk));
      const discounts = contributions
        .filter((c) => c.direction === "benign_discount" || c.delta_risk < 0)
        .sort((a, b) => Math.abs(b.delta_risk) - Math.abs(a.delta_risk));

      let maxAbs = 0.1;
      for (const c of contributions) {
        maxAbs = Math.max(maxAbs, Math.abs(c.delta_risk));
      }

      const fraudSum = drivers.reduce((acc, c) => acc + Math.max(0, c.delta_risk), 0);
      const benignSum = discounts.reduce((acc, c) => acc + Math.abs(Math.min(0, c.delta_risk)), 0);

      return {
        fraudDrivers: drivers,
        benignDiscounts: discounts,
        maxAbsDelta: maxAbs,
        totalFraudDelta: fraudSum,
        totalBenignDiscount: benignSum,
      };
    }, [contributions]);

  if (!open || !summary) {
    return null;
  }

  const currentRisk = summary.monce_tri.calibrated_risk_score;
  const simulatedReduction = recourseSteps.reduce(
    (acc, step) =>
      completedStepIds[step.id] ? acc + step.expected_risk_reduction : acc,
    0
  );
  const projectedRisk = Math.max(0.02, currentRisk - simulatedReduction);
  const projectedDecision = classifyProjectedDecision(
    projectedRisk,
    autoApproveThreshold,
    humanReviewThreshold
  );
  const gapToAutoApprove = Math.max(0, currentRisk - autoApproveThreshold);
  const selectedIds = Object.keys(completedStepIds).filter(
    (id) => completedStepIds[id]
  );

  function toggleStep(stepId: string) {
    setSubmittedNotice(false);
    setCompletedStepIds((prev) => ({ ...prev, [stepId]: !prev[stepId] }));
  }

  async function handleSubmitAppeal() {
    if (!summary || !onSubmitAppeal || submitting) return;
    setSubmitting(true);
    try {
      await onSubmitAppeal({
        campaign_id: summary.campaign_id,
        completed_step_ids: selectedIds,
        projected_risk_score: projectedRisk,
        projected_decision: projectedDecision,
      });
      setSubmittedNotice(true);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="counterfactual-drawer-title"
    >
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-slate-900/45 backdrop-blur-[1px] transition-opacity"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Slide-Over Panel */}
      <aside className="relative z-10 flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl">
        {/* Sticky Header */}
        <header className="border-b border-slate-200 px-6 py-4">
          <div className="flex items-start justify-between gap-4">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded bg-slate-100 px-2 py-0.5 font-mono font-semibold text-slate-700">
                  {summary.campaign_id}
                </span>
                <span className="font-semibold text-indigo-700">
                  Monotonic Counterfactual Recourse
                </span>
              </div>
              <h2
                id="counterfactual-drawer-title"
                className="text-lg font-bold tracking-tight text-slate-900"
              >
                {scriptMode === "bn" ? summary.title_bn : summary.title_en}
              </h2>
              {scriptMode === "bilingual" && (
                <p className="text-xs font-medium text-slate-500">
                  {summary.title_bn}
                </p>
              )}
            </div>

            <div className="flex items-center gap-2">
              {/* Language Switcher */}
              <div
                role="group"
                aria-label="Language display mode"
                className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[11px]"
              >
                {(
                  [
                    { id: "bilingual", label: "EN/বাংলা" },
                    { id: "en", label: "EN" },
                    { id: "bn", label: "বাংলা" },
                  ] as const
                ).map((mode) => (
                  <button
                    key={mode.id}
                    type="button"
                    onClick={() => setScriptMode(mode.id)}
                    className={`rounded px-2 py-1 font-medium transition ${
                      scriptMode === mode.id
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {mode.label}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={onClose}
                aria-label="Close counterfactual explanation drawer"
                className="rounded-lg border border-slate-200 p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
              >
                <svg
                  className="h-4 w-4"
                  viewBox="0 0 20 20"
                  fill="currentColor"
                  aria-hidden="true"
                >
                  <path d="M6.28 5.22a.75.75 0 00-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 101.06 1.06L10 11.06l3.72 3.72a.75.75 0 101.06-1.06L11.06 10l3.72-3.72a.75.75 0 00-1.06-1.06L10 8.94 6.28 5.22z" />
                </svg>
              </button>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <TriageBadge
              decision={summary.monce_tri.triage_decision}
              scriptMode={scriptMode}
              scriptParityVerified={summary.script_parity_verified}
              sybilGateDecision={summary.snr_gate.gate_decision}
              unattestedLinksRejected={summary.snr_gate.unattested_benign_links_rejected}
              attestedLinksHonored={summary.snr_gate.attested_benign_links_honored}
              compact
            />
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                summary.monce_tri.monotonicity_verified
                  ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                  : "bg-rose-50 text-rose-800 ring-1 ring-rose-200"
              }`}
            >
              {summary.monce_tri.monotonicity_verified
                ? "Monotonic Guarantee Active"
                : "Monotonicity Audit Needed"}
            </span>
          </div>
        </header>

        {/* Scrollable Content */}
        <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5">
          {/* Risk Simulation Banner */}
          <div className="grid gap-3 rounded-xl border border-slate-200 bg-slate-50/80 p-4 sm:grid-cols-3">
            <div>
              <p className="text-[11px] font-medium text-slate-500">
                Current Calibrated Risk
              </p>
              <p className="mt-0.5 text-2xl font-bold text-slate-900">
                {(currentRisk * 100).toFixed(1)}%
              </p>
              <p className="font-mono text-[11px] text-slate-500">
                {summary.monce_tri.risk_score_bps} bps
              </p>
            </div>

            <div>
              <p className="text-[11px] font-medium text-slate-500">
                Gap to AUTO_APPROVE (&le;{(autoApproveThreshold * 100).toFixed(0)}%)
              </p>
              <p className="mt-0.5 text-2xl font-bold text-indigo-700">
                {gapToAutoApprove > 0
                  ? `-${(gapToAutoApprove * 100).toFixed(1)}%`
                  : "Cleared"}
              </p>
              <p className="text-[11px] text-slate-500">
                {gapToAutoApprove > 0
                  ? `${Math.round(gapToAutoApprove * 10000)} bps reduction needed`
                  : "Already within approve band"}
              </p>
            </div>

            <div>
              <p className="text-[11px] font-medium text-slate-500">
                Projected After Recourse
              </p>
              <div className="mt-0.5 flex items-baseline gap-2">
                <span className="text-2xl font-bold text-emerald-700">
                  {(projectedRisk * 100).toFixed(1)}%
                </span>
                {simulatedReduction > 0 && (
                  <span className="font-mono text-xs font-semibold text-emerald-700">
                    (-{(simulatedReduction * 100).toFixed(1)}%)
                  </span>
                )}
              </div>
              <p className="mt-0.5 font-mono text-[11px] font-semibold text-slate-700">
                → {projectedDecision}
              </p>
            </div>
          </div>

          {/* Section 1: Per-Feature Monotonic Risk Contributions */}
          <section aria-labelledby="monotonic-contributions-heading">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3
                id="monotonic-contributions-heading"
                className="text-sm font-bold text-slate-900"
              >
                Per-Feature Monotonic Risk Contributions
              </h3>
              <div className="flex items-center gap-3 text-[11px] font-medium">
                <span className="inline-flex items-center gap-1 text-rose-700">
                  <span className="h-2.5 w-2.5 rounded-sm bg-rose-500" />
                  Fraud Drivers (+{(totalFraudDelta * 100).toFixed(1)}%)
                </span>
                <span className="inline-flex items-center gap-1 text-emerald-700">
                  <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />
                  Benign Discount (-{(totalBenignDiscount * 100).toFixed(1)}%)
                </span>
              </div>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              MONCE-Tri enforces monotonic constraints: verified benign evidence strictly reduces risk and can never penalize a legitimate campaigner.
            </p>

            {/* Positive Fraud Drivers */}
            <div className="mt-4 space-y-2.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-rose-700">
                Positive Fraud Drivers (+Δ Risk)
              </p>
              {fraudDrivers.length === 0 ? (
                <p className="rounded-lg border border-dashed border-slate-200 px-3 py-2 text-xs text-slate-500">
                  No elevated fraud drivers detected.
                </p>
              ) : (
                fraudDrivers.map((item) => {
                  const pctWidth = Math.min(
                    100,
                    Math.max(4, (Math.abs(item.delta_risk) / maxAbsDelta) * 100)
                  );
                  return (
                    <div
                      key={item.id}
                      className="rounded-xl border border-rose-100 bg-rose-50/40 p-3"
                    >
                      <div className="flex items-start justify-between gap-2 text-xs">
                        <div>
                          <span className="font-semibold text-slate-900">
                            {scriptMode === "bn" ? item.label_bn : item.label_en}
                          </span>
                          {scriptMode === "bilingual" && (
                            <span className="ml-1.5 text-[11px] text-slate-500">
                              ({item.label_bn})
                            </span>
                          )}
                        </div>
                        <span className="shrink-0 rounded bg-rose-100 px-2 py-0.5 font-mono font-semibold text-rose-900">
                          +{(item.delta_risk * 100).toFixed(1)}%
                        </span>
                      </div>

                      {/* Diverging Bar Track (Right of 0) */}
                      <div className="mt-2 grid grid-cols-2 items-center gap-0">
                        <div className="h-2 rounded-l-full bg-slate-100" />
                        <div className="h-2 overflow-hidden rounded-r-full border-l-2 border-slate-400 bg-slate-200">
                          <div
                            className="h-full rounded-r-full bg-rose-500"
                            style={{ width: `${pctWidth}%` }}
                          />
                        </div>
                      </div>

                      <p className="mt-1.5 text-[11px] text-slate-600">
                        {scriptMode === "bn"
                          ? item.explanation_bn
                          : item.explanation_en}
                      </p>
                      {scriptMode === "bilingual" && (
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {item.explanation_bn}
                        </p>
                      )}
                    </div>
                  );
                })
              )}
            </div>

            {/* Verified Benign Discounts */}
            <div className="mt-4 space-y-2.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-emerald-700">
                Verified Benign Discounts (−Δ Risk)
              </p>
              {benignDiscounts.length === 0 ? (
                <p className="rounded-lg border border-dashed border-slate-200 px-3 py-2 text-xs text-slate-500">
                  No verified benign discounts applied yet. Complete the recourse steps below to unlock monotonic risk reductions.
                </p>
              ) : (
                benignDiscounts.map((item) => {
                  const pctWidth = Math.min(
                    100,
                    Math.max(4, (Math.abs(item.delta_risk) / maxAbsDelta) * 100)
                  );
                  return (
                    <div
                      key={item.id}
                      className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-3"
                    >
                      <div className="flex items-start justify-between gap-2 text-xs">
                        <div>
                          <span className="font-semibold text-slate-900">
                            {scriptMode === "bn" ? item.label_bn : item.label_en}
                          </span>
                          {scriptMode === "bilingual" && (
                            <span className="ml-1.5 text-[11px] text-slate-500">
                              ({item.label_bn})
                            </span>
                          )}
                        </div>
                        <span className="shrink-0 rounded bg-emerald-100 px-2 py-0.5 font-mono font-semibold text-emerald-900">
                          −{(Math.abs(item.delta_risk) * 100).toFixed(1)}%
                        </span>
                      </div>

                      {/* Diverging Bar Track (Left of 0) */}
                      <div className="mt-2 grid grid-cols-2 items-center gap-0">
                        <div className="flex h-2 justify-end overflow-hidden rounded-l-full border-r-2 border-slate-400 bg-slate-200">
                          <div
                            className="h-full rounded-l-full bg-emerald-500"
                            style={{ width: `${pctWidth}%` }}
                          />
                        </div>
                        <div className="h-2 rounded-r-full bg-slate-100" />
                      </div>

                      <p className="mt-1.5 text-[11px] text-slate-600">
                        {scriptMode === "bn"
                          ? item.explanation_bn
                          : item.explanation_en}
                      </p>
                      {scriptMode === "bilingual" && (
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {item.explanation_bn}
                        </p>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </section>

          {/* Section 2: Actionable Step-by-Step Recourse */}
          <section
            aria-labelledby="recourse-steps-heading"
            className="border-t border-slate-200 pt-5"
          >
            <div className="flex items-center justify-between gap-2">
              <h3
                id="recourse-steps-heading"
                className="text-sm font-bold text-slate-900"
              >
                Actionable Recourse Plan · করণীয় ধাপসমূহ
              </h3>
              <span className="text-[11px] text-slate-500">
                Check steps to simulate risk drop
              </span>
            </div>

            <ol className="mt-3 space-y-3">
              {recourseSteps.map((step, index) => {
                const checked = Boolean(completedStepIds[step.id]);
                return (
                  <li
                    key={step.id}
                    className={`rounded-xl border p-4 transition ${
                      checked
                        ? "border-emerald-300 bg-emerald-50/50"
                        : "border-slate-200 bg-white"
                    }`}
                  >
                    <div className="flex items-start gap-3">
                      <input
                        id={`step-${step.id}`}
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleStep(step.id)}
                        className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                      />
                      <div className="flex-1 space-y-1.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <label
                            htmlFor={`step-${step.id}`}
                            className="cursor-pointer text-xs font-bold text-slate-900"
                          >
                            Step {index + 1}:{" "}
                            {scriptMode === "bn" ? step.title_bn : step.title_en}
                          </label>
                          <div className="flex items-center gap-1.5">
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${priorityStyle(
                                step.priority
                              )}`}
                            >
                              {step.priority}
                            </span>
                            <span className="rounded bg-emerald-100 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-900">
                              Est. −{(step.expected_risk_reduction * 100).toFixed(1)}%
                            </span>
                          </div>
                        </div>

                        {scriptMode === "bilingual" && (
                          <p className="text-[11px] font-medium text-slate-600">
                            {step.title_bn}
                          </p>
                        )}

                        <p className="text-xs leading-relaxed text-slate-700">
                          {scriptMode === "bn"
                            ? step.instruction_bn
                            : step.instruction_en}
                        </p>
                        {scriptMode === "bilingual" && (
                          <p className="text-[11px] leading-relaxed text-slate-500">
                            {step.instruction_bn}
                          </p>
                        )}

                        <div className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600 ring-1 ring-slate-200/70">
                          <span className="font-semibold text-slate-800">
                            Required evidence:
                          </span>{" "}
                          {scriptMode === "bn"
                            ? step.required_artifact_bn
                            : step.required_artifact_en}
                        </div>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          </section>
        </div>

        {/* Sticky Footer */}
        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-6 py-4">
          <div className="text-[11px] text-slate-600">
            {submittedNotice ? (
              <span className="font-semibold text-emerald-700">
                ✓ Recourse appeal checklist recorded for moderator re-evaluation.
              </span>
            ) : (
              <span>
                {selectedIds.length} of {recourseSteps.length} recourse steps selected · Projected:{" "}
                <strong className="font-mono text-slate-900">
                  {(projectedRisk * 100).toFixed(1)}% ({projectedDecision})
                </strong>
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-100"
            >
              Close
            </button>
            {onSubmitAppeal && (
              <button
                type="button"
                disabled={selectedIds.length === 0 || submitting}
                onClick={() => void handleSubmitAppeal()}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {submitting
                  ? "Submitting Appeal…"
                  : "Submit Recourse Evidence"}
              </button>
            )}
          </div>
        </footer>
      </aside>
    </div>
  );
}
