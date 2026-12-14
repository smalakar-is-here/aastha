import type {
  ScriptParityMode,
  SnrGateDecision,
  TriageDecision,
} from "@/types/aastha-v020";

export interface TriageBadgeProps {
  decision: TriageDecision;
  scriptMode?: ScriptParityMode;
  scriptParityVerified?: boolean;
  sybilGateDecision?: SnrGateDecision;
  unattestedLinksRejected?: number;
  attestedLinksHonored?: number;
  compact?: boolean;
}

interface DecisionVisualConfig {
  labelEn: string;
  labelBn: string;
  containerClass: string;
  dotClass: string;
}

const DECISION_CONFIG: Record<TriageDecision, DecisionVisualConfig> = {
  AUTO_APPROVE: {
    labelEn: "AUTO_APPROVE",
    labelBn: "স্বয়ংক্রিয় অনুমোদন",
    containerClass:
      "border-emerald-300 bg-emerald-50 text-emerald-900 ring-emerald-600/15",
    dotClass: "bg-emerald-500",
  },
  HUMAN_REVIEW: {
    labelEn: "HUMAN_REVIEW",
    labelBn: "মানব পর্যালোচনা",
    containerClass:
      "border-amber-300 bg-amber-50 text-amber-900 ring-amber-600/15",
    dotClass: "bg-amber-500",
  },
  AUTO_FLAG: {
    labelEn: "AUTO_FLAG",
    labelBn: "স্বয়ংক্রিয় সতর্কতা",
    containerClass:
      "border-rose-300 bg-rose-50 text-rose-900 ring-rose-600/15",
    dotClass: "bg-rose-600",
  },
};

function getSybilIndicator(
  gateDecision?: SnrGateDecision,
  rejected = 0,
  honored = 0
): { label: string; className: string } | null {
  if (!gateDecision) return null;

  switch (gateDecision) {
    case "PASS_SYBIL_CLEAR":
      return {
        label:
          honored > 0
            ? `Sybil Clear · ${honored} Attested`
            : "Sybil Clear · SNR-Gate",
        className: "border-sky-200 bg-sky-50 text-sky-900",
      };
    case "REVIEW_MODERATOR_ATTESTATION":
      return {
        label:
          rejected > 0
            ? `Sybil Guard · ${rejected} Unattested Rejected`
            : "Sybil Attestation Pending",
        className: "border-amber-200 bg-amber-50 text-amber-900",
      };
    case "BLOCK_SYBIL_SUSPECTED":
      return {
        label: `Sybil Blocked · ${rejected} Decoy Rejected`,
        className: "border-rose-300 bg-rose-100 text-rose-950 font-semibold",
      };
  }
}

export function TriageBadge({
  decision,
  scriptMode = "bilingual",
  scriptParityVerified = true,
  sybilGateDecision,
  unattestedLinksRejected = 0,
  attestedLinksHonored = 0,
  compact = false,
}: TriageBadgeProps) {
  const cfg = DECISION_CONFIG[decision];
  const sybil = getSybilIndicator(
    sybilGateDecision,
    unattestedLinksRejected,
    attestedLinksHonored
  );

  const primaryLabel =
    scriptMode === "bn"
      ? cfg.labelBn
      : scriptMode === "en"
        ? cfg.labelEn
        : `${cfg.labelEn} · ${cfg.labelBn}`;

  return (
    <div
      className="flex flex-wrap items-center gap-2"
      role="status"
      aria-label={`Triage decision ${cfg.labelEn}`}
    >
      <span
        className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold tracking-wide ring-1 ring-inset ${cfg.containerClass}`}
      >
        <span
          className={`h-2 w-2 rounded-full ${cfg.dotClass}`}
          aria-hidden="true"
        />
        <span>{primaryLabel}</span>
      </span>

      {!compact && (
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
            scriptParityVerified
              ? "border-slate-200 bg-slate-50 text-slate-700"
              : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
          title="Checks semantic consistency between Bangla (বাংলা) and Latin/English campaign claims"
        >
          <span aria-hidden="true">{scriptParityVerified ? "✓" : "!"}</span>
          <span>
            {scriptParityVerified
              ? "বাংলা / Latin Parity"
              : "Script Parity Mismatch"}
          </span>
        </span>
      )}

      {!compact && sybil && (
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${sybil.className}`}
          title="SNR-Gate Sybil-resistant case-linking attestation status"
        >
          <svg
            className="h-3.5 w-3.5 shrink-0"
            viewBox="0 0 20 20"
            fill="currentColor"
            aria-hidden="true"
          >
            <path
              fillRule="evenodd"
              d="M10 1.944A11.954 11.954 0 012.166 5C2.056 5.649 2 6.319 2 7c0 5.225 3.34 9.67 8 11.317C14.66 16.67 18 12.225 18 7c0-.682-.057-1.35-.166-2.001A11.954 11.954 0 0110 1.944zM13.707 8.707a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
              clipRule="evenodd"
            />
          </svg>
          <span>{sybil.label}</span>
        </span>
      )}
    </div>
  );
}
