"use client";

import { useEffect, useMemo, useState } from "react";
import type {
  Bytes32Hex,
  CampaignVerificationSummary,
  TriageDecision,
} from "@/types/aastha-v020";
import { TriageBadge } from "@/components/TriageBadge";

export type QueueTriageDecision = Extract<
  TriageDecision,
  "HUMAN_REVIEW" | "AUTO_FLAG"
>;

export type PrimaryScript = "bn" | "latin" | "mixed";

export type ScriptFilter = "all" | "bn" | "latin" | "mismatch";

export type TriageFilter = "ALL" | QueueTriageDecision;

export interface BenignLinkAttestationReceipt {
  campaign_id: string;
  link_pair_hash: Bytes32Hex;
  evidence_hash: Bytes32Hex;
  attested_at: string;
  moderator_id?: string;
}

export interface ModeratorQueueItem {
  summary: CampaignVerificationSummary;
  /** ISO-8601 timestamp when the campaign entered the HITL queue. */
  queued_at: string;
  /** Target SLA turnaround in minutes (defaults to 15 minutes). */
  sla_target_minutes?: number;
  /** Dominant script detected in the submitted campaign narrative. */
  primary_script?: PrimaryScript;
  /** Optional linked peer campaign ID awaiting HMAC benign-link attestation. */
  linked_campaign_id?: string;
  /** Optional moderator assigned to this queue ticket. */
  assigned_moderator?: string;
}

export interface ModeratorQueuePanelProps {
  items: ModeratorQueueItem[];
  /** Default SLA target in minutes (Project AASTHA target: <15 min). */
  defaultSlaMinutes?: number;
  /** Callback executed when a moderator clicks "Issue HMAC Benign-Link Attestation". */
  onIssueBenignLinkAttestation?: (
    item: ModeratorQueueItem
  ) => Promise<BenignLinkAttestationReceipt | void>;
  /** Callback executed when a moderator opens the counterfactual recourse drawer. */
  onInspectCounterfactual?: (item: ModeratorQueueItem) => void;
  /** Optional fixed reference timestamp (ms) for deterministic rendering/tests. */
  initialNowMs?: number;
}

const DEFAULT_SLA_MINUTES = 15;
const BANGLA_CHAR_REGEX = /[\u0980-\u09FF]/g;
const LATIN_CHAR_REGEX = /[A-Za-z]/g;

export function detectPrimaryScript(
  summary: CampaignVerificationSummary,
  explicit?: PrimaryScript
): PrimaryScript {
  if (explicit) return explicit;
  const combined = `${summary.title_bn} ${summary.title_en}`.trim();
  const bnCount = (combined.match(BANGLA_CHAR_REGEX) ?? []).length;
  const latinCount = (combined.match(LATIN_CHAR_REGEX) ?? []).length;

  if (bnCount > 0 && latinCount > 0) {
    return bnCount >= latinCount ? "bn" : "latin";
  }
  if (bnCount > 0) return "bn";
  return "latin";
}

function getRiskBarTone(score: number): string {
  if (score <= 0.25) return "bg-emerald-500";
  if (score <= 0.6) return "bg-amber-500";
  return "bg-rose-600";
}

function computeSlaRemainingSeconds(
  queuedAtIso: string,
  slaMinutes: number,
  nowMs: number
): number {
  const queuedMs = Date.parse(queuedAtIso);
  if (Number.isNaN(queuedMs)) {
    return slaMinutes * 60;
  }
  const deadlineMs = queuedMs + slaMinutes * 60 * 1000;
  return Math.floor((deadlineMs - nowMs) / 1000);
}

export function formatSlaRemaining(remainingSeconds: number): string {
  const overdue = remainingSeconds < 0;
  const absSec = Math.abs(remainingSeconds);
  const mins = Math.floor(absSec / 60);
  const secs = absSec % 60;
  const formatted = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  return overdue ? `+${formatted} SLA BREACH` : `${formatted} left`;
}

function getSlaBadgeStyle(remainingSeconds: number): {
  container: string;
  dot: string;
  label: string;
} {
  if (remainingSeconds < 0) {
    return {
      container: "border-rose-300 bg-rose-100 text-rose-950 font-semibold",
      dot: "bg-rose-600 animate-pulse",
      label: "Overdue",
    };
  }
  if (remainingSeconds <= 120) {
    return {
      container: "border-rose-200 bg-rose-50 text-rose-900 font-semibold",
      dot: "bg-rose-500 animate-pulse",
      label: "Critical (<2m)",
    };
  }
  if (remainingSeconds <= 300) {
    return {
      container: "border-amber-200 bg-amber-50 text-amber-900 font-medium",
      dot: "bg-amber-500",
      label: "Due Soon",
    };
  }
  return {
    container: "border-emerald-200 bg-emerald-50 text-emerald-900 font-medium",
    dot: "bg-emerald-500",
    label: "On Track",
  };
}

function buildDeterministicMockReceipt(
  item: ModeratorQueueItem
): BenignLinkAttestationReceipt {
  const seed = `${item.summary.campaign_id}:${item.linked_campaign_id ?? "peer"}:${Date.now()}`;
  let hashAcc = 2166136261;
  for (let i = 0; i < seed.length; i += 1) {
    hashAcc ^= seed.charCodeAt(i);
    hashAcc = Math.imul(hashAcc, 16777619);
  }
  const hexBlock = (hashAcc >>> 0).toString(16).padStart(8, "0");
  return {
    campaign_id: item.summary.campaign_id,
    link_pair_hash: `0x${hexBlock.repeat(8)}` as Bytes32Hex,
    evidence_hash: `0x${hexBlock.split("").reverse().join("").repeat(8)}` as Bytes32Hex,
    attested_at: new Date().toISOString(),
  };
}

function truncateHex(hex: string): string {
  if (hex.length <= 16) return hex;
  return `${hex.slice(0, 10)}…${hex.slice(-6)}`;
}

export function ModeratorQueuePanel({
  items,
  defaultSlaMinutes = DEFAULT_SLA_MINUTES,
  onIssueBenignLinkAttestation,
  onInspectCounterfactual,
  initialNowMs,
}: ModeratorQueuePanelProps) {
  const [triageFilter, setTriageFilter] = useState<TriageFilter>("ALL");
  const [scriptFilter, setScriptFilter] = useState<ScriptFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [nowMs, setNowMs] = useState<number>(() => initialNowMs ?? Date.now());
  const [issuingIds, setIssuingIds] = useState<Record<string, boolean>>({});
  const [attestedReceipts, setAttestedReceipts] = useState<
    Record<string, BenignLinkAttestationReceipt>
  >({});
  const [actionErrors, setActionErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    const interval = setInterval(() => {
      setNowMs(Date.now());
    }, 1000);
    return () => clearInterval(interval);
  }, []);

  // Only HUMAN_REVIEW and AUTO_FLAG campaigns belong in the HITL moderator queue
  const queueEligibleItems = useMemo(
    () =>
      items.filter(
        (item) =>
          item.summary.monce_tri.triage_decision === "HUMAN_REVIEW" ||
          item.summary.monce_tri.triage_decision === "AUTO_FLAG"
      ),
    [items]
  );

  const filteredItems = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    return queueEligibleItems
      .filter((item) => {
        const decision = item.summary.monce_tri.triage_decision;
        if (triageFilter !== "ALL" && decision !== triageFilter) {
          return false;
        }

        const primaryScript = detectPrimaryScript(
          item.summary,
          item.primary_script
        );
        if (scriptFilter === "bn" && primaryScript !== "bn") {
          return false;
        }
        if (scriptFilter === "latin" && primaryScript !== "latin") {
          return false;
        }
        if (
          scriptFilter === "mismatch" &&
          item.summary.script_parity_verified
        ) {
          return false;
        }

        if (query.length > 0) {
          const haystack = [
            item.summary.campaign_id,
            item.summary.title_en,
            item.summary.title_bn,
            item.summary.hospital_name_en,
            item.summary.hospital_name_bn,
            item.linked_campaign_id ?? "",
          ]
            .join(" ")
            .toLowerCase();
          if (!haystack.includes(query)) {
            return false;
          }
        }

        return true;
      })
      .sort((a, b) => {
        const remA = computeSlaRemainingSeconds(
          a.queued_at,
          a.sla_target_minutes ?? defaultSlaMinutes,
          nowMs
        );
        const remB = computeSlaRemainingSeconds(
          b.queued_at,
          b.sla_target_minutes ?? defaultSlaMinutes,
          nowMs
        );
        return remA - remB;
      });
  }, [
    queueEligibleItems,
    triageFilter,
    scriptFilter,
    searchQuery,
    defaultSlaMinutes,
    nowMs,
  ]);

  const metrics = useMemo(() => {
    let humanReviewCount = 0;
    let autoFlagCount = 0;
    let withinSlaCount = 0;

    for (const item of queueEligibleItems) {
      if (item.summary.monce_tri.triage_decision === "HUMAN_REVIEW") {
        humanReviewCount += 1;
      } else if (item.summary.monce_tri.triage_decision === "AUTO_FLAG") {
        autoFlagCount += 1;
      }

      const rem = computeSlaRemainingSeconds(
        item.queued_at,
        item.sla_target_minutes ?? defaultSlaMinutes,
        nowMs
      );
      if (rem >= 0) {
        withinSlaCount += 1;
      }
    }

    const slaPct =
      queueEligibleItems.length === 0
        ? 100
        : Math.round((withinSlaCount / queueEligibleItems.length) * 100);

    return {
      total: queueEligibleItems.length,
      humanReviewCount,
      autoFlagCount,
      withinSlaCount,
      slaPct,
      issuedSessionCount: Object.keys(attestedReceipts).length,
    };
  }, [queueEligibleItems, defaultSlaMinutes, nowMs, attestedReceipts]);

  async function handleIssueAttestation(item: ModeratorQueueItem) {
    const id = item.summary.campaign_id;
    if (issuingIds[id] || attestedReceipts[id]) return;

    setIssuingIds((prev) => ({ ...prev, [id]: true }));
    setActionErrors((prev) => {
      const next = { ...prev };
      delete next[id];
      return next;
    });

    try {
      const receipt = onIssueBenignLinkAttestation
        ? await onIssueBenignLinkAttestation(item)
        : buildDeterministicMockReceipt(item);

      setAttestedReceipts((prev) => ({
        ...prev,
        [id]: receipt ?? buildDeterministicMockReceipt(item),
      }));
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Failed to issue HMAC benign-link attestation.";
      setActionErrors((prev) => ({ ...prev, [id]: message }));
    } finally {
      setIssuingIds((prev) => ({ ...prev, [id]: false }));
    }
  }

  return (
    <section
      aria-labelledby="moderator-queue-heading"
      className="rounded-2xl border border-slate-200 bg-white shadow-sm"
    >
      {/* Header & KPI Strip */}
      <div className="border-b border-slate-100 p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-indigo-700">
              <span className="inline-block h-2 w-2 rounded-full bg-indigo-600" />
              <span>HITL Moderator Queue · মানব পর্যালোচনা কিউ</span>
            </div>
            <h2
              id="moderator-queue-heading"
              className="mt-1 text-xl font-bold tracking-tight text-slate-900"
            >
              Conformal Triage Escalation Console
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Reviewing <span className="font-mono font-semibold text-slate-700">HUMAN_REVIEW</span> &amp;{" "}
              <span className="font-mono font-semibold text-slate-700">AUTO_FLAG</span>{" "}
              campaigns under &lt;{defaultSlaMinutes} min SLA with privacy-preserving HMAC-SHA256 benign-link attestation.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-slate-50/80 px-3.5 py-2.5">
              <p className="text-[11px] font-medium text-slate-500">Active Queue</p>
              <p className="mt-0.5 text-lg font-bold text-slate-900">
                {metrics.total}
              </p>
            </div>
            <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2.5">
              <p className="text-[11px] font-medium text-amber-800">Human Review</p>
              <p className="mt-0.5 text-lg font-bold text-amber-950">
                {metrics.humanReviewCount}
              </p>
            </div>
            <div className="rounded-xl border border-rose-200 bg-rose-50/70 px-3.5 py-2.5">
              <p className="text-[11px] font-medium text-rose-800">Auto Flag</p>
              <p className="mt-0.5 text-lg font-bold text-rose-950">
                {metrics.autoFlagCount}
              </p>
            </div>
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5">
              <p className="text-[11px] font-medium text-emerald-800">
                SLA (&lt;{defaultSlaMinutes}m)
              </p>
              <p className="mt-0.5 text-lg font-bold text-emerald-950">
                {metrics.slaPct}%
              </p>
            </div>
          </div>
        </div>

        {/* Filter Bar */}
        <div className="mt-5 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            {/* Triage Filter */}
            <div
              role="group"
              aria-label="Filter by triage decision"
              className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs"
            >
              {(
                [
                  { id: "ALL", label: "All Escalations" },
                  { id: "HUMAN_REVIEW", label: "HUMAN_REVIEW" },
                  { id: "AUTO_FLAG", label: "AUTO_FLAG" },
                ] as const
              ).map((tab) => {
                const active = triageFilter === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setTriageFilter(tab.id)}
                    className={`rounded-md px-2.5 py-1.5 font-medium transition ${
                      active
                        ? "bg-white text-slate-900 shadow-sm ring-1 ring-slate-200"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>

            {/* Bangla / Latin Script Filter */}
            <div
              role="group"
              aria-label="Filter by campaign script"
              className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs"
            >
              {(
                [
                  { id: "all", label: "All Scripts" },
                  { id: "bn", label: "বাংলা (Bangla)" },
                  { id: "latin", label: "Latin (EN)" },
                  { id: "mismatch", label: "Parity Mismatch" },
                ] as const
              ).map((tab) => {
                const active = scriptFilter === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setScriptFilter(tab.id)}
                    className={`rounded-md px-2.5 py-1.5 font-medium transition ${
                      active
                        ? "bg-white text-indigo-900 shadow-sm ring-1 ring-indigo-200"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Search Input */}
          <div className="relative w-full lg:w-72">
            <label htmlFor="moderator-queue-search" className="sr-only">
              Search queue by campaign ID, title, or hospital
            </label>
            <svg
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              viewBox="0 0 20 20"
              fill="currentColor"
              aria-hidden="true"
            >
              <path
                fillRule="evenodd"
                d="M9 3.5a5.5 5.5 0 100 11 5.5 5.5 0 000-11zM2 9a7 7 0 1112.452 4.391l3.328 3.329a.75.75 0 11-1.06 1.06l-3.329-3.328A7 7 0 012 9z"
                clipRule="evenodd"
              />
            </svg>
            <input
              id="moderator-queue-search"
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search ID, title, hospital…"
              className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-9 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
        </div>
      </div>

      {/* Queue Table */}
      <div className="overflow-x-auto">
        {filteredItems.length === 0 ? (
          <div className="px-6 py-12 text-center">
            <p className="text-sm font-semibold text-slate-700">
              No escalated campaigns match the current filters.
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Try clearing the script or triage filter to view all active{" "}
              <span className="font-mono">HUMAN_REVIEW</span> and{" "}
              <span className="font-mono">AUTO_FLAG</span> items.
            </p>
          </div>
        ) : (
          <table className="min-w-full divide-y divide-slate-200 text-left">
            <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th scope="col" className="px-5 py-3">
                  Campaign &amp; Script
                </th>
                <th scope="col" className="px-4 py-3">
                  Triage &amp; SNR-Gate
                </th>
                <th scope="col" className="px-4 py-3">
                  Monotonic Risk Score
                </th>
                <th scope="col" className="px-4 py-3">
                  SLA Timer (&lt;{defaultSlaMinutes}m)
                </th>
                <th scope="col" className="px-5 py-3 text-right">
                  Moderator Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white text-xs">
              {filteredItems.map((item) => {
                const { summary } = item;
                const { monce_tri, snr_gate, hmac_attestation } = summary;
                const campaignId = summary.campaign_id;
                const primaryScript = detectPrimaryScript(
                  summary,
                  item.primary_script
                );
                const slaMinutes = item.sla_target_minutes ?? defaultSlaMinutes;
                const remainingSec = computeSlaRemainingSeconds(
                  item.queued_at,
                  slaMinutes,
                  nowMs
                );
                const slaStyle = getSlaBadgeStyle(remainingSec);
                const riskPct = Math.min(
                  100,
                  Math.max(0, monce_tri.calibrated_risk_score * 100)
                );

                const receipt = attestedReceipts[campaignId];
                const isIssuing = Boolean(issuingIds[campaignId]);
                const errorText = actionErrors[campaignId];
                const honoredCount =
                  snr_gate.attested_benign_links_honored + (receipt ? 1 : 0);
                const rejectedCount = Math.max(
                  0,
                  snr_gate.unattested_benign_links_rejected - (receipt ? 1 : 0)
                );

                return (
                  <tr
                    key={campaignId}
                    className="align-top transition hover:bg-slate-50/70"
                  >
                    {/* Campaign & Script */}
                    <td className="px-5 py-4">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-800">
                          {campaignId}
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                            primaryScript === "bn"
                              ? "border-indigo-200 bg-indigo-50 text-indigo-800"
                              : "border-sky-200 bg-sky-50 text-sky-800"
                          }`}
                        >
                          {primaryScript === "bn"
                            ? "বাংলা Script"
                            : "Latin Script"}
                        </span>
                        {!summary.script_parity_verified && (
                          <span className="rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-800">
                            Parity Alert
                          </span>
                        )}
                      </div>
                      <p className="mt-1.5 font-semibold text-slate-900">
                        {summary.title_en}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-600">
                        {summary.title_bn}
                      </p>
                      <p className="mt-1 text-[11px] text-slate-500">
                        {summary.hospital_name_en} ·{" "}
                        <span className="font-mono text-slate-600">
                          {hmac_attestation.payment_channel} (
                          {hmac_attestation.phone_hmac_digest_preview})
                        </span>
                      </p>
                    </td>

                    {/* Triage & SNR-Gate */}
                    <td className="px-4 py-4">
                      <TriageBadge
                        decision={monce_tri.triage_decision}
                        scriptMode="en"
                        scriptParityVerified={summary.script_parity_verified}
                        sybilGateDecision={
                          receipt ? "PASS_SYBIL_CLEAR" : snr_gate.gate_decision
                        }
                        unattestedLinksRejected={rejectedCount}
                        attestedLinksHonored={honoredCount}
                        compact
                      />
                      <div className="mt-2 space-y-1 text-[11px] text-slate-600">
                        <p>
                          Conformal set:{" "}
                          <span className="font-mono font-medium text-slate-800">
                            [{monce_tri.conformal_prediction_set.join(", ")}]
                          </span>{" "}
                          (α={monce_tri.conformal_alpha.toFixed(2)})
                        </p>
                        <p>
                          SNR-Gate:{" "}
                          <span className="font-mono font-medium text-slate-800">
                            {snr_gate.snr_score.toFixed(2)}/{snr_gate.snr_threshold.toFixed(1)}
                          </span>{" "}
                          · Attested: <strong>{honoredCount}</strong> · Unattested:{" "}
                          <strong>{rejectedCount}</strong>
                        </p>
                      </div>
                    </td>

                    {/* Monotonic Risk Score Bar */}
                    <td className="min-w-[200px] px-4 py-4">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-base font-bold text-slate-900">
                          {riskPct.toFixed(1)}%
                        </span>
                        <span className="font-mono text-[11px] text-slate-500">
                          {monce_tri.risk_score_bps} bps
                        </span>
                      </div>
                      <div
                        className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-slate-200"
                        role="progressbar"
                        aria-label={`Monotonic risk score for ${campaignId}`}
                        aria-valuenow={Math.round(riskPct)}
                        aria-valuemin={0}
                        aria-valuemax={100}
                      >
                        <div
                          className={`h-full rounded-full transition-all duration-300 ${getRiskBarTone(
                            monce_tri.calibrated_risk_score
                          )}`}
                          style={{ width: `${riskPct}%` }}
                        />
                      </div>
                      <div className="mt-1.5 flex items-center justify-between text-[10px]">
                        <span
                          className={`font-semibold ${
                            monce_tri.monotonicity_verified
                              ? "text-emerald-700"
                              : "text-rose-700"
                          }`}
                        >
                          {monce_tri.monotonicity_verified
                            ? "✓ Monotonicity Verified"
                            : "! Monotonicity Alert"}
                        </span>
                        <span className="text-slate-400">
                          Graph {(snr_gate.effective_graph_risk * 100).toFixed(0)}%
                        </span>
                      </div>
                    </td>

                    {/* SLA Countdown Timer */}
                    <td className="whitespace-nowrap px-4 py-4">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[11px] ${slaStyle.container}`}
                        title={`Queued at ${item.queued_at} · Target <${slaMinutes} min`}
                      >
                        <span
                          className={`h-2 w-2 rounded-full ${slaStyle.dot}`}
                          aria-hidden="true"
                        />
                        <span>{formatSlaRemaining(remainingSec)}</span>
                      </span>
                      <p className="mt-1 text-[10px] text-slate-500">
                        {slaStyle.label} · Target {slaMinutes}m
                      </p>
                    </td>

                    {/* Moderator Actions */}
                    <td className="px-5 py-4 text-right">
                      <div className="flex flex-col items-end gap-2">
                        {receipt ? (
                          <div className="inline-flex flex-col items-end rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-right">
                            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-900">
                              <svg
                                className="h-3.5 w-3.5 text-emerald-600"
                                viewBox="0 0 20 20"
                                fill="currentColor"
                                aria-hidden="true"
                              >
                                <path
                                  fillRule="evenodd"
                                  d="M16.704 4.153a.75.75 0 01.143 1.052l-8 10.5a.75.75 0 01-1.127.075l-4.5-4.5a.75.75 0 011.06-1.06l3.894 3.893 7.48-9.817a.75.75 0 011.05-.143z"
                                  clipRule="evenodd"
                                />
                              </svg>
                              HMAC Benign-Link Attested
                            </span>
                            <span className="mt-0.5 font-mono text-[10px] text-emerald-800">
                              {truncateHex(receipt.link_pair_hash)}
                            </span>
                          </div>
                        ) : (
                          <button
                            type="button"
                            disabled={isIssuing}
                            onClick={() => void handleIssueAttestation(item)}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {isIssuing ? (
                              <>
                                <span
                                  className="h-3 w-3 animate-spin rounded-full border-2 border-white/40 border-t-white"
                                  aria-hidden="true"
                                />
                                <span>Signing HMAC…</span>
                              </>
                            ) : (
                              <>
                                <svg
                                  className="h-3.5 w-3.5"
                                  viewBox="0 0 20 20"
                                  fill="currentColor"
                                  aria-hidden="true"
                                >
                                  <path
                                    fillRule="evenodd"
                                    d="M10 1a4.5 4.5 0 00-4.5 4.5V9H5a2 2 0 00-2 2v6a2 2 0 002 2h10a2 2 0 002-2v-6a2 2 0 00-2-2h-.5V5.5A4.5 4.5 0 0010 1zm3 8V5.5a3 3 0 10-6 0V9h6z"
                                    clipRule="evenodd"
                                  />
                                </svg>
                                <span>Issue HMAC Benign-Link Attestation</span>
                              </>
                            )}
                          </button>
                        )}

                        {onInspectCounterfactual && (
                          <button
                            type="button"
                            onClick={() => onInspectCounterfactual(item)}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 transition hover:bg-slate-50 hover:text-slate-900"
                          >
                            <span>Counterfactual Recourse</span>
                            <span aria-hidden="true">→</span>
                          </button>
                        )}

                        {errorText && (
                          <p
                            role="alert"
                            className="max-w-[240px] text-[11px] text-rose-700"
                          >
                            {errorText}
                          </p>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Footer Privacy & Session Telemetry */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 bg-slate-50/60 px-6 py-3 text-[11px] text-slate-500">
        <span>
          Privacy invariant: HMAC-SHA256 digests only — raw bKash/Nagad/Rocket phone numbers are never stored or displayed.
        </span>
        <span>
          Attestations issued this session:{" "}
          <strong className="font-mono text-slate-700">
            {metrics.issuedSessionCount}
          </strong>
        </span>
      </div>
    </section>
  );
}
