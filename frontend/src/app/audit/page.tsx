"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  BadgeCheck,
  Building2,
  CheckCircle2,
  Eye,
  HandHeart,
  Landmark,
  Link2,
  Loader2,
  Lock,
  Receipt,
  Search,
  ShieldCheck,
  Vault,
} from "lucide-react";
import SecureDocumentModal from "@/components/common/SecureDocumentModal";
import Navbar from "@/components/layout/Navbar";
import { ApiClientError } from "@/lib/api";
import {
  disbursementToPreviewDocument,
  fetchAllDisbursements,
  fetchPublicAuditOverview,
  formatBdt,
  getPaymentMethodLabel,
  lookupDonationReceipt,
} from "@/lib/campaignApi";
import type {
  AuditBlock,
  AuditOverviewResponse,
  Disbursement,
  Donation,
  EvidenceDocument,
} from "@/types/campaign";

function friendlyEventHeading(eventType: string): string {
  switch (eventType) {
    case "CAMPAIGN_SUBMITTED":
      return "New Appeal Submitted";
    case "EVIDENCE_HASHED":
      return "Supporting Document Sealed";
    case "CAMPAIGN_APPROVED":
      return "Human Verifier Approved Appeal";
    case "CAMPAIGN_REJECTED":
      return "Appeal Rejected by Verifier";
    case "DONATION_RECORDED":
      return "Verified BDT Donation Received";
    case "FUNDS_DISBURSED":
      return "Funds Paid Directly to Care / Relief";
    case "DISBURSEMENT_RECEIPT_LOCKED":
      return "Paid Hospital / Supplier Receipt Locked";
    default:
      return eventType.replaceAll("_", " ");
  }
}

function PublicAuditContent() {
  const searchParams = useSearchParams();
  const initialReceipt = searchParams.get("receipt") ?? "";

  const [overview, setOverview] = useState<AuditOverviewResponse | null>(null);
  const [disbursements, setDisbursements] = useState<Disbursement[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Receipt Verification Lookup
  const [receiptInput, setReceiptInput] = useState(initialReceipt);
  const [lookingUp, setLookingUp] = useState(false);
  const [verifiedReceipt, setVerifiedReceipt] = useState<Donation | null>(null);
  const [receiptError, setReceiptError] = useState<string | null>(null);

  // View Toggle (Plain English for Citizens vs. Technical Blocks for Auditors)
  const [ledgerMode, setLedgerMode] = useState<"simple" | "technical">(
    "simple"
  );
  const [previewDoc, setPreviewDoc] = useState<EvidenceDocument | null>(null);

  const loadPublicAudit = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [overviewRes, disbRes] = await Promise.all([
        fetchPublicAuditOverview(),
        fetchAllDisbursements(),
      ]);
      setOverview(overviewRes);
      setDisbursements(disbRes);
    } catch (err) {
      setLoadError(
        err instanceof ApiClientError
          ? err.message
          : "Could not load public audit records."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPublicAudit();
  }, [loadPublicAudit]);

  const runReceiptLookup = useCallback(async (code: string) => {
    const trimmed = code.trim();
    if (!trimmed) return;
    setLookingUp(true);
    setReceiptError(null);
    setVerifiedReceipt(null);
    try {
      const found = await lookupDonationReceipt(trimmed);
      setVerifiedReceipt(found);
    } catch (err) {
      setReceiptError(
        err instanceof ApiClientError
          ? err.message
          : "No verified receipt found for that code."
      );
    } finally {
      setLookingUp(false);
    }
  }, []);

  useEffect(() => {
    if (initialReceipt) {
      setReceiptInput(initialReceipt);
      void runReceiptLookup(initialReceipt);
    }
  }, [initialReceipt, runReceiptLookup]);

  function handleLookupSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void runReceiptLookup(receiptInput);
  }

  const orderedBlocks: AuditBlock[] = overview
    ? [...overview.blocks].reverse()
    : [];

  return (
    <div className="min-h-screen bg-[#FAF9F7] text-[#111827]">
      <Navbar />

      {/* Hero Header */}
      <section className="relative overflow-hidden bg-[#0E172A] pt-[124px] pb-16 text-white">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_20%_25%,_rgba(37,99,235,0.25),_transparent_50%),radial-gradient(circle_at_85%_75%,_rgba(217,78,52,0.22),_transparent_45%)]" />
        <div className="relative z-10 mx-auto max-w-[1360px] px-4 sm:px-6 lg:px-10">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-300 hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Home
          </Link>

          <div className="mt-5 flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
            <div className="max-w-2xl">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1 text-xs font-bold ${
                  overview?.chainValid !== false
                    ? "border-emerald-400/30 bg-emerald-500/15 text-emerald-300"
                    : "border-rose-400/30 bg-rose-500/15 text-rose-200"
                }`}
              >
                {overview?.chainValid !== false ? (
                  <ShieldCheck className="h-4 w-4" />
                ) : (
                  <AlertTriangle className="h-4 w-4" />
                )}
                {loading
                  ? "Verifying Public Ledger..."
                  : overview?.chainValid
                    ? "Public Ledger 100% Intact & Unaltered"
                    : "Ledger Integrity Warning"}
              </span>
              <h1 className="mt-4 font-[family-name:var(--font-display)] text-3xl font-extrabold tracking-tight sm:text-5xl">
                Public Transparency & Receipt Explorer
              </h1>
              <p className="mt-3 text-sm leading-relaxed text-slate-300 sm:text-base">
                Open to every citizen—no login needed. Verify any donation
                receipt, check how much has been paid directly to hospitals and
                relief suppliers, and confirm that zero records have been
                altered.
              </p>
            </div>

            {overview && (
              <div className="rounded-2xl border border-white/10 bg-white/[0.06] px-5 py-4 text-xs backdrop-blur-sm">
                <p className="font-bold text-[#93C5FD]">
                  Live Cryptographic Audit Check
                </p>
                <p className="mt-1 text-slate-200">
                  {overview.integrityMessage}
                </p>
              </div>
            )}
          </div>
        </div>
      </section>

      <main className="mx-auto max-w-[1360px] space-y-10 px-4 py-10 sm:px-6 lg:px-10">
        {loadError && (
          <div className="flex items-center gap-2.5 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{loadError}</span>
          </div>
        )}

        {/* 4 Platform-Wide Live Financial Accountability Cards */}
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              label: "Total Verified Raised",
              value: overview ? formatBdt(overview.totalRaisedBdt) : "—",
              sub: `${overview?.totalApprovedCampaigns ?? 0} verified active appeals`,
              icon: HandHeart,
              tone: "bg-[#D94E34]/10 text-[#D94E34]",
            },
            {
              label: "Paid Directly to Care",
              value: overview ? formatBdt(overview.totalDisbursedBdt) : "—",
              sub: `${overview?.totalDisbursementsCount ?? 0} verified hospital/relief payouts`,
              icon: Landmark,
              tone: "bg-emerald-100 text-emerald-700",
            },
            {
              label: "Held Safely in Escrow",
              value: overview ? formatBdt(overview.remainingEscrowBdt) : "—",
              sub: "Awaiting next verified hospital invoice",
              icon: Vault,
              tone: "bg-blue-100 text-[#2563EB]",
            },
            {
              label: "Locked Audit Records",
              value: overview ? `${overview.totalBlocks}` : "—",
              sub: `${overview?.totalDonationsCount ?? 0} logged receipt(s)`,
              icon: Lock,
              tone: "bg-[#0E172A]/10 text-[#0E172A]",
            },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.label}
                className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs"
              >
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold text-slate-500">
                    {card.label}
                  </p>
                  <div
                    className={`flex h-9 w-9 items-center justify-center rounded-xl ${card.tone}`}
                  >
                    <Icon className="h-4 w-4" />
                  </div>
                </div>
                <p className="mt-3 font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#0E172A]">
                  {card.value}
                </p>
                <p className="mt-1 text-xs text-slate-500">{card.sub}</p>
              </div>
            );
          })}
        </div>

        {/* Instant Public Receipt Verification Box */}
        <section className="rounded-[26px] border border-slate-200 bg-white p-6 shadow-xs sm:p-8">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-bold text-[#2563EB]">
              <Receipt className="h-3.5 w-3.5" />
              Verify Any Donation Receipt
            </span>
            <h2 className="mt-3 font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#0E172A]">
              Check if your donation is permanently recorded
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Enter your Aastha receipt number below to confirm the exact BDT
              amount, campaign, and permanent ledger proof.
            </p>
          </div>

          <form
            onSubmit={handleLookupSubmit}
            className="mt-5 flex flex-col gap-3 sm:flex-row"
          >
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-4 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={receiptInput}
                onChange={(e) => setReceiptInput(e.target.value)}
                placeholder="Enter receipt number (e.g., AS-2026-409101)"
                className="w-full rounded-full border border-slate-300 bg-[#FAF9F7] py-3 pr-5 pl-11 font-[family-name:var(--font-mono)] text-sm text-[#0E172A] outline-none focus:border-[#0E172A] focus:bg-white"
              />
            </div>
            <button
              type="submit"
              disabled={lookingUp}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[#D94E34] px-7 py-3 text-sm font-bold text-white shadow-md hover:bg-[#BF3F27] disabled:opacity-60"
            >
              {lookingUp ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <BadgeCheck className="h-4 w-4" />
              )}
              Verify Receipt
            </button>
          </form>

          {/* Sample Receipt Quick-Test Chips */}
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>Try a live sample receipt:</span>
            {["AS-2026-409101", "AS-2026-409102", "AS-2026-409103"].map(
              (sample) => (
                <button
                  key={sample}
                  type="button"
                  onClick={() => {
                    setReceiptInput(sample);
                    void runReceiptLookup(sample);
                  }}
                  className="rounded-full border border-slate-200 bg-[#FAF9F7] px-3 py-1 font-[family-name:var(--font-mono)] text-[11px] font-semibold text-[#0E172A] hover:border-[#2563EB] hover:text-[#2563EB]"
                >
                  {sample}
                </button>
              )
            )}
          </div>

          {receiptError && (
            <div className="mt-5 flex items-center gap-2 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-700">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{receiptError}</span>
            </div>
          )}

          {verifiedReceipt && (
            <div className="mt-5 rounded-2xl border border-emerald-200 bg-emerald-50/60 p-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-3 py-1 text-xs font-bold text-white">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Authentic Verified Receipt
                  </span>
                  <h3 className="mt-3 font-[family-name:var(--font-display)] text-lg font-extrabold text-[#0E172A]">
                    {verifiedReceipt.campaignTitle}
                  </h3>
                  <p className="mt-1 text-xs text-slate-600">
                    Supporter:{" "}
                    <strong>{verifiedReceipt.donorDisplayName}</strong> • Via{" "}
                    <strong>
                      {getPaymentMethodLabel(verifiedReceipt.paymentMethod)}
                    </strong>{" "}
                    ({verifiedReceipt.payerAccountMasked})
                  </p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Institution: {verifiedReceipt.institutionName} • Txn:{" "}
                    {verifiedReceipt.transactionId}
                  </p>
                </div>

                <div className="text-left sm:text-right">
                  <p className="font-[family-name:var(--font-display)] text-2xl font-extrabold text-emerald-700">
                    {formatBdt(verifiedReceipt.amountBdt)}
                  </p>
                  <p className="mt-1 font-[family-name:var(--font-mono)] text-xs font-bold text-[#0E172A]">
                    {verifiedReceipt.receiptNumber}
                  </p>
                  {verifiedReceipt.paidAt && (
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {new Date(verifiedReceipt.paidAt).toLocaleString("en-GB")}
                    </p>
                  )}
                </div>
              </div>

              {verifiedReceipt.auditBlockHash && (
                <p className="mt-4 truncate rounded-xl bg-white/80 px-3.5 py-2 font-[family-name:var(--font-mono)] text-[11px] text-[#2563EB]">
                  <Lock className="mr-1.5 inline h-3.5 w-3.5" />
                  Ledger Seal: {verifiedReceipt.auditBlockHash}
                </p>
              )}
            </div>
          )}
        </section>

        {/* Verified Direct Hospital & Relief Disbursements */}
        <section className="space-y-4">
          <div>
            <h2 className="font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#0E172A]">
              Direct Payouts to Hospitals & Relief Suppliers
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Every payout below was verified and transferred directly toward
              care—never handed out without a recorded reference.
            </p>
          </div>

          {loading ? (
            <div className="flex items-center justify-center rounded-2xl border border-slate-200 bg-white py-12">
              <Loader2 className="h-6 w-6 animate-spin text-[#D94E34]" />
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
              {disbursements.map((d) => {
                const docForModal = disbursementToPreviewDocument(d);
                return (
                  <div
                    key={d.id}
                    className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-700">
                          <Building2 className="h-3.5 w-3.5" />
                          Direct Transfer
                        </span>
                        <span className="font-[family-name:var(--font-display)] text-lg font-extrabold text-emerald-700">
                          {formatBdt(d.amountBdt)}
                        </span>
                      </div>
                      <h3 className="mt-3 font-[family-name:var(--font-display)] text-base font-extrabold text-[#0E172A]">
                        {d.recipientName}
                      </h3>
                      <p className="mt-1 text-xs text-slate-600">{d.purpose}</p>
                      <p className="mt-2 text-[11px] text-slate-500">
                        For: <strong>{d.campaignTitle}</strong>
                      </p>
                    </div>

                    <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3.5">
                      <span className="font-[family-name:var(--font-mono)] text-[11px] text-slate-500">
                        {d.transferReference}
                      </span>
                      {docForModal ? (
                        <button
                          type="button"
                          onClick={() => setPreviewDoc(docForModal)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#0E172A] px-3 py-1.5 text-[11px] font-bold text-white hover:bg-[#2563EB]"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          View Paid Bill
                        </button>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-700">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Verified by {d.recordedByName.split("(")[0].trim()}
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* Full Public Accountability Ledger (Simple vs. Technical Mode) */}
        <section className="space-y-4">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div>
              <h2 className="font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#0E172A]">
                Public Accountability Log
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Every appeal submission, verification, donation, and payout in
                permanent chronological order.
              </p>
            </div>

            <div className="inline-flex rounded-full border border-slate-200 bg-white p-1">
              <button
                type="button"
                onClick={() => setLedgerMode("simple")}
                className={`rounded-full px-4 py-1.5 text-xs font-bold transition-colors ${
                  ledgerMode === "simple"
                    ? "bg-[#0E172A] text-white"
                    : "text-slate-600 hover:text-[#0E172A]"
                }`}
              >
                Simple Timeline
              </button>
              <button
                type="button"
                onClick={() => setLedgerMode("technical")}
                className={`rounded-full px-4 py-1.5 text-xs font-bold transition-colors ${
                  ledgerMode === "technical"
                    ? "bg-[#0E172A] text-white"
                    : "text-slate-600 hover:text-[#0E172A]"
                }`}
              >
                Technical Hash Chain
              </button>
            </div>
          </div>

          <div className="space-y-3">
            {orderedBlocks.map((block) => (
              <div
                key={block.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-bold text-[#1D4ED8]">
                      {friendlyEventHeading(block.eventType)}
                    </span>
                    {ledgerMode === "technical" && (
                      <span className="rounded-lg bg-[#0E172A] px-2.5 py-1 font-[family-name:var(--font-mono)] text-[11px] font-bold text-white">
                        Block #{block.blockIndex}
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-slate-500">
                    {new Date(block.createdAt).toLocaleString("en-GB", {
                      day: "numeric",
                      month: "short",
                      year: "numeric",
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </div>

                <p className="mt-2.5 text-sm font-semibold text-[#0E172A]">
                  {block.summary}
                </p>

                {ledgerMode === "technical" && (
                  <div className="mt-3 grid grid-cols-1 gap-2 rounded-xl bg-[#FAF9F7] p-3 font-[family-name:var(--font-mono)] text-[11px] lg:grid-cols-2">
                    <div className="truncate text-slate-500">
                      <Link2 className="mr-1 inline h-3.5 w-3.5 text-slate-400" />
                      Prev: {block.previousHash}
                    </div>
                    <div className="truncate font-semibold text-[#2563EB]">
                      <Lock className="mr-1 inline h-3.5 w-3.5" />
                      Hash: {block.blockHash}
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      </main>

      <SecureDocumentModal
        document={previewDoc}
        viewerLabel="Public Audit Viewer"
        onClose={() => setPreviewDoc(null)}
      />
    </div>
  );
}

export default function PublicAuditPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[#FAF9F7]">
          <Loader2 className="h-7 w-7 animate-spin text-[#D94E34]" />
        </div>
      }
    >
      <PublicAuditContent />
    </Suspense>
  );
}