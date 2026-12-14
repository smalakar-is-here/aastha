"use client";

import { useState } from "react";
import type {
  BlockchainEscrowAttestation,
  EscrowMilestone,
  MilestoneReleaseState,
} from "@/types/aastha-v020";

export interface MilestoneEscrowTrackerProps {
  escrow: BlockchainEscrowAttestation;
}

const STATE_STYLES: Record<
  MilestoneReleaseState,
  { badge: string; dot: string; label: string }
> = {
  RELEASED: {
    badge: "border-emerald-200 bg-emerald-50 text-emerald-900",
    dot: "bg-emerald-500 text-white",
    label: "Released to Hospital",
  },
  READY_FOR_RELEASE: {
    badge: "border-sky-200 bg-sky-50 text-sky-900",
    dot: "bg-sky-600 text-white",
    label: "Ready for Disbursement",
  },
  LOCKED_IN_ESCROW: {
    badge: "border-slate-200 bg-slate-100 text-slate-700",
    dot: "bg-slate-400 text-white",
    label: "Locked in Escrow",
  },
  REFUNDABLE: {
    badge: "border-rose-200 bg-rose-50 text-rose-900",
    dot: "bg-rose-600 text-white",
    label: "Frozen · Donor Refundable",
  },
};

function shortenHex(hex: string, head = 10, tail = 8): string {
  if (hex.length <= head + tail + 3) return hex;
  return `${hex.slice(0, head)}…${hex.slice(-tail)}`;
}

function formatBdt(amount: number): string {
  return `BDT ${amount.toLocaleString("en-BD")}`;
}

export function MilestoneEscrowTracker({ escrow }: MilestoneEscrowTrackerProps) {
  const [selectedIndex, setSelectedIndex] = useState<number>(0);
  const [copiedField, setCopiedField] = useState<string | null>(null);

  const selectedMilestone: EscrowMilestone | undefined =
    escrow.milestones[selectedIndex] ?? escrow.milestones[0];

  const raisedPct =
    escrow.target_amount_bdt > 0
      ? Math.min(100, Math.round((escrow.total_raised_bdt / escrow.target_amount_bdt) * 100))
      : 0;

  async function handleCopy(label: string, value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(label);
      setTimeout(() => setCopiedField(null), 1800);
    } catch {
      setCopiedField(null);
    }
  }

  const isFlagged =
    escrow.campaign_status === "FLAGGED" || escrow.triage_decision === "AUTO_FLAG";

  return (
    <section
      aria-labelledby="escrow-tracker-heading"
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 border-b border-slate-100 pb-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span className="rounded-full bg-purple-50 px-2.5 py-0.5 font-semibold text-purple-800 ring-1 ring-purple-200">
              {escrow.network === "polygon_pos"
                ? "Polygon PoS (Chain 137)"
                : `Polygon Amoy (Chain ${escrow.chain_id})`}
            </span>
            <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 font-semibold text-emerald-900 ring-1 ring-emerald-200">
              Gas Cost: {escrow.polygon_gas_cost_bdt_range} / release
            </span>
          </div>
          <h2
            id="escrow-tracker-heading"
            className="mt-2 text-lg font-bold tracking-tight text-slate-900"
          >
            Milestone Escrow &amp; On-Chain Attestation Tracker
          </h2>
          <p className="text-xs text-slate-500">
            AasthaMilestoneEscrow.sol · On-Chain Campaign #{escrow.onchain_campaign_id} ·
            Strict Beneficiary / Hospital Wallet Separation
          </p>
        </div>

        <div className="text-left sm:text-right">
          <div className="text-xs text-slate-500">Escrow Funded ({raisedPct}%)</div>
          <div className="text-lg font-bold text-slate-900">
            {formatBdt(escrow.total_raised_bdt)}{" "}
            <span className="text-xs font-normal text-slate-500">
              / {formatBdt(escrow.target_amount_bdt)}
            </span>
          </div>
          <div className="text-xs text-emerald-700">
            Released to Hospital: {formatBdt(escrow.total_released_bdt)}
          </div>
        </div>
      </div>

      {/* On-Chain AI Attestation Hash & Wallet Separation */}
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
          <div className="flex items-center justify-between text-[11px] font-medium text-slate-500">
            <span>On-Chain AI Triage Attestation Hash (bytes32)</span>
            <button
              type="button"
              onClick={() => handleCopy("ai_report_hash", escrow.ai_report_hash)}
              className="rounded bg-white px-2 py-0.5 font-semibold text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100"
            >
              {copiedField === "ai_report_hash" ? "Copied" : "Copy Hash"}
            </button>
          </div>
          <p className="mt-1.5 break-all font-mono text-xs text-slate-800">
            {escrow.ai_report_hash}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            Contract: <span className="font-mono">{shortenHex(escrow.contract_address)}</span>{" "}
            · Oracle: <span className="font-mono">{shortenHex(escrow.oracle_signer)}</span>
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs">
          <div className="font-medium text-slate-600">
            Wallet Separation Invariant (Beneficiary ≠ Hospital)
          </div>
          <dl className="mt-2 space-y-1 text-[11px]">
            <div className="flex justify-between gap-2">
              <dt className="text-slate-500">Hospital Payout Wallet:</dt>
              <dd className="font-mono font-semibold text-slate-800">
                {shortenHex(escrow.hospital_wallet)}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-slate-500">Beneficiary Identity Wallet:</dt>
              <dd className="font-mono text-slate-700">
                {shortenHex(escrow.beneficiary_wallet)}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-slate-500">Moderator Approval:</dt>
              <dd className="font-semibold text-slate-800">
                {escrow.moderator_verified ? "Verified On-Chain" : "Pending / Not Required"}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {/* Donor Refund Protection Banner */}
      <div
        className={`mt-4 rounded-xl border p-4 text-xs ${
          isFlagged
            ? "border-rose-300 bg-rose-50 text-rose-950"
            : "border-emerald-200 bg-emerald-50/70 text-emerald-950"
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
          <span>
            {isFlagged
              ? "Donor Refund Protection Triggered · দাতা অর্থ ফেরত সুরক্ষা সক্রিয়"
              : "Donor Refund Protection Active · দাতা অর্থ ফেরত সুরক্ষা"}
          </span>
          <span className="rounded-full bg-white/80 px-2.5 py-0.5 font-mono text-[11px]">
            {isFlagged ? "claimRefund() UNLOCKED" : "Escrow Guardrails Enforced"}
          </span>
        </div>
        <p className="mt-1.5 leading-relaxed">{escrow.donor_refund_note_en}</p>
        <p className="mt-1 text-[11px] opacity-85">{escrow.donor_refund_note_bn}</p>
      </div>

      {/* Interactive Milestone Stepper */}
      <div className="mt-6">
        <h3 className="text-sm font-semibold text-slate-900">
          Interactive Milestone Disbursement Stepper
        </h3>
        <ol
          className="mt-3 grid gap-3 sm:grid-cols-3"
          role="tablist"
          aria-label="Escrow milestones"
        >
          {escrow.milestones.map((milestone, idx) => {
            const style = STATE_STYLES[milestone.state];
            const isSelected = idx === selectedIndex;
            return (
              <li key={milestone.milestone_index}>
                <button
                  type="button"
                  role="tab"
                  aria-selected={isSelected}
                  onClick={() => setSelectedIndex(idx)}
                  className={`flex h-full w-full flex-col justify-between rounded-xl border p-3.5 text-left transition ${
                    isSelected
                      ? "border-slate-900 bg-slate-900 text-white shadow-sm"
                      : "border-slate-200 bg-white text-slate-900 hover:border-slate-300 hover:bg-slate-50"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold ${
                          isSelected ? "bg-white text-slate-900" : style.dot
                        }`}
                      >
                        {milestone.milestone_index + 1}
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                          isSelected
                            ? "border-slate-700 bg-slate-800 text-slate-100"
                            : style.badge
                        }`}
                      >
                        {style.label}
                      </span>
                    </div>
                    <div className="mt-2.5 text-sm font-semibold">
                      {milestone.title_en}
                    </div>
                    <div
                      className={`mt-0.5 text-[11px] ${
                        isSelected ? "text-slate-300" : "text-slate-500"
                      }`}
                    >
                      {milestone.title_bn}
                    </div>
                  </div>
                  <div className="mt-3 flex items-baseline justify-between border-t border-current/10 pt-2 text-xs">
                    <span className="font-bold">{formatBdt(milestone.amount_bdt)}</span>
                    <span
                      className={`font-mono text-[10px] ${
                        isSelected ? "text-slate-300" : "text-slate-500"
                      }`}
                    >
                      Gas {milestone.estimated_gas_cost_bdt}
                    </span>
                  </div>
                </button>
              </li>
            );
          })}
        </ol>

        {/* Selected Milestone Detail Panel */}
        {selectedMilestone && (
          <div
            role="tabpanel"
            className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-slate-900">
                Milestone #{selectedMilestone.milestone_index + 1}:{" "}
                {selectedMilestone.title_en}
              </div>
              <span className="font-mono text-slate-600">
                {formatBdt(selectedMilestone.amount_bdt)} · Gas{" "}
                {selectedMilestone.estimated_gas_cost_bdt}
              </span>
            </div>
            <p className="mt-1.5 text-slate-600">{selectedMilestone.description}</p>

            <dl className="mt-3 grid gap-2 border-t border-slate-200 pt-3 sm:grid-cols-2">
              <div>
                <dt className="text-[11px] text-slate-500">Hospital Receipt Hash</dt>
                <dd className="mt-0.5 font-mono text-slate-800">
                  {selectedMilestone.receipt_hash
                    ? shortenHex(selectedMilestone.receipt_hash, 14, 10)
                    : "Pending hospital invoice upload"}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] text-slate-500">Polygon PoS Transaction</dt>
                <dd className="mt-0.5 font-mono text-slate-800">
                  {selectedMilestone.tx_hash
                    ? shortenHex(selectedMilestone.tx_hash, 14, 10)
                    : "Not yet disbursed"}
                </dd>
              </div>
            </dl>
          </div>
        )}
      </div>
    </section>
  );
}
