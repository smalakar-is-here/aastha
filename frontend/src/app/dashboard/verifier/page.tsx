"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  BadgeCheck,
  Building2,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Eye,
  FileSearch,
  Landmark,
  LayoutDashboard,
  Loader2,
  Lock,
  MapPin,
  Receipt,
  RefreshCw,
  ShieldCheck,
  Upload,
  XCircle,
} from "lucide-react";
import ProtectedRoute from "@/components/auth/ProtectedRoute";
import SecureDocumentModal from "@/components/common/SecureDocumentModal";
import DashboardShell, {
  type SidebarNavItem,
} from "@/components/dashboard/DashboardShell";
import MlAnalysisPanel from "@/components/verifier/MlAnalysisPanel";
import { useAuth } from "@/context/AuthContext";
import { ApiClientError, checkVerifierAccess } from "@/lib/api";
import {
  attachDisbursementReceipt,
  disbursementToPreviewDocument,
  fetchAllCampaignsForStaff,
  fetchAllDisbursements,
  fetchPendingCampaigns,
  formatBdt,
  formatFileSize,
  getCategoryLabel,
  recordDisbursement,
  resolveMediaUrl,
  reviewCampaign,
} from "@/lib/campaignApi";
import type {
  Campaign,
  Disbursement,
  EvidenceDocument,
} from "@/types/campaign";

type VerifierTab = "queue" | "payouts" | "all";

export default function VerifierDashboardPage() {
  const { user, token } = useAuth();

  const [activeTab, setActiveTab] = useState<VerifierTab>("queue");
  const [pendingList, setPendingList] = useState<Campaign[]>([]);
  const [allList, setAllList] = useState<Campaign[]>([]);
  const [disbursements, setDisbursements] = useState<Disbursement[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [previewDoc, setPreviewDoc] = useState<EvidenceDocument | null>(null);

  const [notesById, setNotesById] = useState<Record<string, string>>({});
  const [submittingId, setSubmittingId] = useState<string | null>(null);

  // Payout Form State
  const [payoutCampaignId, setPayoutCampaignId] = useState<string>("");
  const [recipientName, setRecipientName] = useState<string>("");
  const [purpose, setPurpose] = useState<string>("");
  const [payoutAmount, setPayoutAmount] = useState<string>("");
  const [transferReference, setTransferReference] = useState<string>("");
  const [payoutReceiptFile, setPayoutReceiptFile] = useState<File | null>(null);
  const [payoutSubmitting, setPayoutSubmitting] = useState<boolean>(false);
  const [attachingReceiptId, setAttachingReceiptId] = useState<string | null>(
    null
  );

  const [checkingRbac, setCheckingRbac] = useState(false);
  const [rbacResult, setRbacResult] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [pendingRes, allRes, disbRes] = await Promise.all([
        fetchPendingCampaigns(token),
        fetchAllCampaignsForStaff(token),
        fetchAllDisbursements(),
      ]);
      setPendingList(pendingRes.campaigns);
      setAllList(allRes.campaigns);
      setDisbursements(disbRes);

      const firstApproved = allRes.campaigns.find(
        (c) => c.status === "APPROVED"
      );
      setPayoutCampaignId((prev) => prev || firstApproved?.id || "");
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Could not load verification queue."
      );
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleReview(campaign: Campaign, approved: boolean) {
    if (!token) return;
    const note = (notesById[campaign.id] ?? "").trim();
    if (note.length < 5) {
      setError(
        "Please write a brief verification note (at least 5 characters) explaining your decision."
      );
      return;
    }

    setSubmittingId(campaign.id);
    setError(null);
    setBanner(null);

    try {
      const updated = await reviewCampaign(
        campaign.id,
        { approved, note },
        token
      );
      setBanner(
        approved
          ? `Approved & published "${updated.title}". Signed decision anchored to the audit ledger.`
          : `Rejected "${updated.title}". Decision recorded on the audit ledger.`
      );
      setNotesById((prev) => {
        const next = { ...prev };
        delete next[campaign.id];
        return next;
      });
      await loadData();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Failed to submit verification decision."
      );
    } finally {
      setSubmittingId(null);
    }
  }

  async function handleRecordPayout(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!token || !payoutCampaignId) return;

    setPayoutSubmitting(true);
    setError(null);
    setBanner(null);

    try {
      const saved = await recordDisbursement(
        {
          campaignId: payoutCampaignId,
          recipientName: recipientName.trim(),
          purpose: purpose.trim(),
          amountBdt: Number(payoutAmount),
          transferReference: transferReference.trim(),
        },
        token
      );

      let notice = `Disbursed ${formatBdt(saved.amountBdt)} to ${saved.recipientName} and anchored payout block on ledger.`;
      if (payoutReceiptFile) {
        await attachDisbursementReceipt(saved.id, payoutReceiptFile, token);
        notice = `Disbursed ${formatBdt(saved.amountBdt)} to ${saved.recipientName} and sealed paid receipt with SHA-256.`;
      }

      setRecipientName("");
      setPurpose("");
      setPayoutAmount("");
      setTransferReference("");
      setPayoutReceiptFile(null);
      setBanner(notice);
      await loadData();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Could not record disbursement."
      );
    } finally {
      setPayoutSubmitting(false);
    }
  }

  async function handleAttachReceiptToExisting(
    disbursementId: string,
    file: File
  ) {
    if (!token) return;
    setAttachingReceiptId(disbursementId);
    setError(null);
    setBanner(null);

    try {
      const updated = await attachDisbursementReceipt(
        disbursementId,
        file,
        token
      );
      setBanner(
        `Paid receipt "${updated.receiptOriginalFileName}" sealed and published on the public audit log.`
      );
      await loadData();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Failed to upload paid receipt."
      );
    } finally {
      setAttachingReceiptId(null);
    }
  }

  async function runLiveSecurityCheck() {
    if (!token) return;
    setCheckingRbac(true);
    setRbacResult(null);
    try {
      const res = await checkVerifierAccess(token);
      setRbacResult(`${res.status}: ${res.message}`);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "RBAC check failed."
      );
    } finally {
      setCheckingRbac(false);
    }
  }

  const approvedCampaigns = allList.filter((c) => c.status === "APPROVED");
  const selectedPayoutCampaign = approvedCampaigns.find(
    (c) => c.id === payoutCampaignId
  );
  const selectedEscrow = selectedPayoutCampaign
    ? Math.max(
        0,
        selectedPayoutCampaign.raisedAmountBdt -
          selectedPayoutCampaign.disbursedAmountBdt
      )
    : 0;

  const navItems: SidebarNavItem[] = [
    {
      label: "Pending Review Queue",
      onClick: () => setActiveTab("queue"),
      icon: LayoutDashboard,
      active: activeTab === "queue",
      badge: `${pendingList.length}`,
    },
    {
      label: "Payouts & Paid Bills",
      onClick: () => setActiveTab("payouts"),
      icon: Landmark,
      active: activeTab === "payouts",
      badge: `${disbursements.length}`,
    },
    {
      label: "All Appeals Registry",
      onClick: () => setActiveTab("all"),
      icon: ClipboardCheck,
      active: activeTab === "all",
      badge: `${allList.length}`,
    },
  ];

  return (
    <ProtectedRoute allowedRoles={["VERIFIER"]}>
      <DashboardShell
        portalTitle="Verifier Console"
        portalSubtitle="Inspect submitted evidence, publish verified appeals, and lock direct hospital disbursements"
        navItems={navItems}
      >
        <div className="mb-7 flex flex-col justify-between gap-5 rounded-[26px] bg-[#0E172A] p-7 text-white shadow-lg sm:p-8 lg:flex-row lg:items-center">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#2563EB]/25 px-3 py-1 text-xs font-semibold text-[#93C5FD]">
              <ShieldCheck className="h-3.5 w-3.5" />
              Authorized Human Verifier
            </span>
            <h2 className="mt-3 font-[family-name:var(--font-display)] text-2xl font-extrabold sm:text-3xl">
              {user?.fullName}
            </h2>
            <p className="mt-1.5 max-w-2xl text-sm text-slate-300">
              Review supporting papers privately, approve verified appeals, and
              record direct BDT payouts with sealed hospital/relief invoices.
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              onClick={() => void runLiveSecurityCheck()}
              disabled={checkingRbac}
              className="inline-flex items-center gap-2 rounded-full bg-[#2563EB] px-5 py-2.5 text-xs font-bold text-white hover:bg-[#1D4ED8] disabled:opacity-60"
            >
              {checkingRbac ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <BadgeCheck className="h-3.5 w-3.5" />
              )}
              Verify RBAC Session
            </button>
            <button
              type="button"
              onClick={() => void loadData()}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/10 px-4 py-2.5 text-xs font-semibold text-white hover:bg-white/15"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </div>

        {rbacResult && (
          <div className="mb-5 flex items-center gap-2 rounded-2xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs font-semibold text-[#1D4ED8]">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            {rbacResult}
          </div>
        )}
        {banner && (
          <div className="mb-5 flex items-start gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3.5 text-sm text-emerald-800">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
            <span>{banner}</span>
          </div>
        )}
        {error && (
          <div className="mb-5 flex items-start gap-2.5 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3.5 text-sm text-rose-700">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* TAB 1: PENDING QUEUE */}
        {activeTab === "queue" && (
          <div className="space-y-5">
            {loading ? (
              <div className="flex items-center justify-center rounded-2xl border border-slate-200 bg-white py-16">
                <Loader2 className="h-6 w-6 animate-spin text-[#2563EB]" />
                <span className="ml-2.5 text-sm font-medium text-slate-600">
                  Loading pending appeals...
                </span>
              </div>
            ) : pendingList.length === 0 ? (
              <div className="rounded-[24px] border border-slate-200 bg-white p-12 text-center">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600">
                  <CheckCircle2 className="h-7 w-7" />
                </div>
                <h3 className="mt-4 font-[family-name:var(--font-display)] text-lg font-extrabold text-[#0E172A]">
                  All caught up!
                </h3>
                <p className="mt-1.5 text-sm text-slate-600">
                  No campaigns are currently awaiting human verification.
                </p>
              </div>
            ) : (
              pendingList.map((campaign) => {
                const busy = submittingId === campaign.id;
                return (
                  <div
                    key={campaign.id}
                    className="rounded-[24px] border border-slate-200 bg-white p-6 shadow-xs"
                  >
                    <div className="flex flex-col justify-between gap-4 border-b border-slate-100 pb-5 lg:flex-row">
                      <div className="flex flex-col gap-4 sm:flex-row">
                        <img
                          src={resolveMediaUrl(
                            campaign.coverImageUrl,
                            campaign.category
                          )}
                          alt={campaign.title}
                          className="h-24 w-full shrink-0 rounded-2xl object-cover sm:w-32"
                        />
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800">
                              <Clock className="h-3.5 w-3.5" />
                              Pending Review
                            </span>
                            <span className="rounded-full bg-[#F2EFE9] px-3 py-1 text-xs font-semibold text-[#0E172A]">
                              {getCategoryLabel(campaign.category)}
                            </span>
                            <span className="flex items-center gap-1 text-xs text-slate-500">
                              <MapPin className="h-3.5 w-3.5 text-[#D94E34]" />
                              {campaign.location}
                            </span>
                          </div>
                          <h3 className="mt-2.5 font-[family-name:var(--font-display)] text-xl font-extrabold text-[#0E172A]">
                            {campaign.title}
                          </h3>
                          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
                            <span>
                              <strong>Beneficiary:</strong>{" "}
                              {campaign.beneficiaryName}
                            </span>
                            <span className="inline-flex items-center gap-1">
                              <Building2 className="h-3.5 w-3.5 text-[#2563EB]" />
                              {campaign.institutionName}
                            </span>
                            <span>
                              <strong>Submitted by:</strong>{" "}
                              {campaign.fundraiserName}
                            </span>
                          </p>
                        </div>
                      </div>

                      <div className="shrink-0 rounded-2xl bg-[#FAF9F7] px-5 py-3.5 text-left lg:text-right">
                        <p className="text-[11px] font-semibold text-slate-500 uppercase">
                          Requested Goal
                        </p>
                        <p className="mt-0.5 font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#D94E34]">
                          {formatBdt(campaign.goalAmountBdt)}
                        </p>
                      </div>
                    </div>

                    <p className="mt-4 text-sm leading-relaxed text-slate-700">
                      {campaign.summary}
                    </p>

                    <div className="mt-5 rounded-2xl border border-slate-200 bg-[#FAF9F7] p-4">
                      <p className="flex items-center gap-1.5 text-xs font-bold text-[#0E172A]">
                        <FileSearch className="h-4 w-4 text-[#2563EB]" />
                        Submitted Supporting Documents (
                        {campaign.documents.length})
                      </p>

                      {campaign.documents.length === 0 ? (
                        <p className="mt-2 text-xs text-amber-800">
                          No evidence files uploaded yet by the fundraiser.
                        </p>
                      ) : (
                        <div className="mt-3 grid grid-cols-1 gap-2.5 md:grid-cols-2">
                          {campaign.documents.map((doc) => (
                            <div
                              key={doc.id}
                              className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5"
                            >
                              <div className="min-w-0">
                                <p className="truncate text-xs font-bold text-[#0E172A]">
                                  {doc.originalFileName}
                                </p>
                                <p className="text-[11px] text-slate-500">
                                  {doc.documentType.replaceAll("_", " ")} •{" "}
                                  {formatFileSize(doc.fileSizeBytes)}
                                  {doc.sensitive ? " • Private NID" : ""}
                                </p>
                                <p className="mt-1 truncate font-[family-name:var(--font-mono)] text-[10px] text-[#2563EB]">
                                  <Lock className="mr-1 inline h-3 w-3" />
                                  {doc.sha256Hash}
                                </p>
                              </div>
                              <button
                                type="button"
                                onClick={() => setPreviewDoc(doc)}
                                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-[#0E172A] px-3 py-1.5 text-[11px] font-bold text-white hover:bg-[#2563EB]"
                              >
                                <Eye className="h-3.5 w-3.5" />
                                Inspect
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    {token && (
                      <MlAnalysisPanel
                        campaignId={campaign.id}
                        token={token}
                        titleOf={(id) => allList.find((c) => c.id === id)?.title}
                      />
                    )}

                    <div className="mt-5 border-t border-slate-100 pt-5">
                      <label className="block text-xs font-bold text-[#0E172A]">
                        Signed Verification Note (Recorded Permanently on Audit
                        Ledger)
                      </label>
                      <textarea
                        rows={2}
                        value={notesById[campaign.id] ?? ""}
                        onChange={(e) =>
                          setNotesById((prev) => ({
                            ...prev,
                            [campaign.id]: e.target.value,
                          }))
                        }
                        placeholder="e.g., Called hospital billing desk and verified cost estimate, doctor seal, and patient ID."
                        className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm outline-none focus:border-[#0E172A]"
                      />

                      <div className="mt-4 flex flex-wrap items-center justify-end gap-3">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleReview(campaign, false)}
                          className="inline-flex items-center gap-1.5 rounded-full border border-rose-300 bg-rose-50 px-5 py-2.5 text-xs font-bold text-rose-700 transition-colors hover:bg-rose-100 disabled:opacity-50"
                        >
                          <XCircle className="h-4 w-4" />
                          Reject Appeal
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleReview(campaign, true)}
                          className="inline-flex items-center gap-1.5 rounded-full bg-emerald-600 px-6 py-2.5 text-xs font-bold text-white shadow-md transition-colors hover:bg-emerald-700 disabled:opacity-50"
                        >
                          {busy ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : (
                            <BadgeCheck className="h-4 w-4" />
                          )}
                          Approve & Publish Live
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        )}

        {/* TAB 2: DIRECT HOSPITAL / RELIEF PAYOUTS & PAID BILLS */}
        {activeTab === "payouts" && (
          <div className="grid grid-cols-1 gap-7 lg:grid-cols-12">
            {/* Record New Payout Form */}
            <div className="rounded-[24px] border border-slate-200 bg-white p-6 shadow-xs lg:col-span-5">
              <h3 className="font-[family-name:var(--font-display)] text-lg font-extrabold text-[#0E172A]">
                Record Direct Payout
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                Disburse verified funds from escrow directly to a hospital desk
                or relief supplier and seal the paid invoice.
              </p>

              <form onSubmit={handleRecordPayout} className="mt-5 space-y-4">
                <div>
                  <label className="block text-xs font-bold text-[#0E172A]">
                    Select Approved Campaign
                  </label>
                  <select
                    required
                    value={payoutCampaignId}
                    onChange={(e) => setPayoutCampaignId(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-xs font-semibold text-[#0E172A]"
                  >
                    {approvedCampaigns.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.title}
                      </option>
                    ))}
                  </select>
                </div>

                {selectedPayoutCampaign && (
                  <div className="grid grid-cols-3 gap-2 rounded-xl bg-[#FAF9F7] p-3 text-center">
                    <div>
                      <p className="text-[10px] font-semibold text-slate-500">
                        Raised
                      </p>
                      <p className="text-xs font-extrabold text-[#0E172A]">
                        {formatBdt(selectedPayoutCampaign.raisedAmountBdt)}
                      </p>
                    </div>
                    <div className="border-x border-slate-200">
                      <p className="text-[10px] font-semibold text-slate-500">
                        Disbursed
                      </p>
                      <p className="text-xs font-extrabold text-emerald-700">
                        {formatBdt(selectedPayoutCampaign.disbursedAmountBdt)}
                      </p>
                    </div>
                    <div>
                      <p className="text-[10px] font-semibold text-slate-500">
                        Escrow Left
                      </p>
                      <p className="text-xs font-extrabold text-[#2563EB]">
                        {formatBdt(selectedEscrow)}
                      </p>
                    </div>
                  </div>
                )}

                <div>
                  <label className="block text-xs font-bold text-[#0E172A]">
                    Hospital / Supplier Recipient Name
                  </label>
                  <input
                    type="text"
                    required
                    minLength={3}
                    value={recipientName}
                    onChange={(e) => setRecipientName(e.target.value)}
                    placeholder="e.g., National Heart Foundation Billing Desk"
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-xs outline-none focus:border-[#0E172A]"
                  />
                </div>

                <div>
                  <label className="block text-xs font-bold text-[#0E172A]">
                    Purpose / Invoice Description
                  </label>
                  <input
                    type="text"
                    required
                    minLength={5}
                    value={purpose}
                    onChange={(e) => setPurpose(e.target.value)}
                    placeholder="e.g., Surgery ICU deposit & lab tests"
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-xs outline-none focus:border-[#0E172A]"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-bold text-[#0E172A]">
                      Amount (BDT)
                    </label>
                    <input
                      type="number"
                      required
                      min={100}
                      max={selectedEscrow || undefined}
                      step={100}
                      value={payoutAmount}
                      onChange={(e) => setPayoutAmount(e.target.value)}
                      placeholder="50000"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-xs font-bold outline-none focus:border-[#0E172A]"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-[#0E172A]">
                      Bank / MFS Transfer Ref
                    </label>
                    <input
                      type="text"
                      required
                      minLength={3}
                      value={transferReference}
                      onChange={(e) => setTransferReference(e.target.value)}
                      placeholder="BEFTN-2026-9912"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-xs outline-none focus:border-[#0E172A]"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-bold text-[#0E172A]">
                    Attach Paid Hospital / Supplier Bill (Optional Now)
                  </label>
                  <input
                    type="file"
                    accept=".pdf,image/jpeg,image/png,image/webp"
                    onChange={(e) =>
                      setPayoutReceiptFile(e.target.files?.[0] ?? null)
                    }
                    className="mt-1.5 block w-full rounded-xl border border-slate-300 bg-[#FAF9F7] px-3 py-1.5 text-xs text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-[#0E172A] file:px-3 file:py-1 file:text-xs file:font-semibold file:text-white"
                  />
                </div>

                <button
                  type="submit"
                  disabled={payoutSubmitting || selectedEscrow < 100}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-[#D94E34] py-3 text-xs font-bold text-white shadow-md hover:bg-[#BF3F27] disabled:opacity-50"
                >
                  {payoutSubmitting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Recording & Anchoring...
                    </>
                  ) : (
                    <>
                      <Landmark className="h-4 w-4" />
                      Record Verified Disbursement
                    </>
                  )}
                </button>
              </form>
            </div>

            {/* Recorded Payouts History */}
            <div className="space-y-4 lg:col-span-7">
              <h3 className="font-[family-name:var(--font-display)] text-lg font-extrabold text-[#0E172A]">
                Recorded Disbursements ({disbursements.length})
              </h3>

              {disbursements.length === 0 ? (
                <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
                  No disbursements recorded yet.
                </div>
              ) : (
                disbursements.map((d) => {
                  const docForModal = disbursementToPreviewDocument(d);
                  const uploadingHere = attachingReceiptId === d.id;

                  return (
                    <div
                      key={d.id}
                      className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-bold text-emerald-700">
                            <CheckCircle2 className="h-3 w-3" />
                            Disbursed Directly
                          </span>
                          <h4 className="mt-2 font-[family-name:var(--font-display)] text-base font-extrabold text-[#0E172A]">
                            {d.recipientName}
                          </h4>
                          <p className="text-xs font-medium text-slate-600">
                            {d.purpose}
                          </p>
                          <p className="mt-1 text-[11px] text-slate-500">
                            Campaign: {d.campaignTitle} • Ref:{" "}
                            <strong>{d.transferReference}</strong>
                          </p>
                        </div>

                        <div className="text-left sm:text-right">
                          <p className="font-[family-name:var(--font-display)] text-xl font-extrabold text-emerald-700">
                            {formatBdt(d.amountBdt)}
                          </p>
                          <p className="text-[11px] text-slate-400">
                            {new Date(d.disbursedAt).toLocaleDateString(
                              "en-GB",
                              {
                                day: "numeric",
                                month: "short",
                                year: "numeric",
                              }
                            )}
                          </p>
                        </div>
                      </div>

                      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3.5">
                        {docForModal ? (
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#2563EB]">
                              <Receipt className="h-3.5 w-3.5" />
                              {d.receiptOriginalFileName}
                            </span>
                            <button
                              type="button"
                              onClick={() => setPreviewDoc(docForModal)}
                              className="inline-flex items-center gap-1 rounded-lg bg-[#0E172A] px-3 py-1.5 text-[11px] font-bold text-white hover:bg-[#2563EB]"
                            >
                              <Eye className="h-3.5 w-3.5" />
                              Preview Bill
                            </button>
                          </div>
                        ) : (
                          <span className="text-xs text-amber-700">
                            No paid bill scan attached yet
                          </span>
                        )}

                        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-slate-300 bg-[#FAF9F7] px-3.5 py-1.5 text-[11px] font-bold text-[#0E172A] hover:border-[#0E172A]">
                          {uploadingHere ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Upload className="h-3.5 w-3.5 text-[#D94E34]" />
                          )}
                          {d.hasReceiptFile
                            ? "Replace Paid Bill"
                            : "Upload Paid Bill"}
                          <input
                            type="file"
                            accept=".pdf,image/jpeg,image/png,image/webp"
                            disabled={uploadingHere}
                            onChange={(e) => {
                              const file = e.target.files?.[0];
                              if (file) {
                                void handleAttachReceiptToExisting(d.id, file);
                              }
                            }}
                            className="hidden"
                          />
                        </label>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        )}

        {/* TAB 3: ALL APPEALS REGISTRY */}
        {activeTab === "all" && (
          <div className="overflow-hidden rounded-[24px] border border-slate-200 bg-white shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-[#FAF9F7] text-xs font-bold text-slate-600 uppercase">
                  <tr>
                    <th className="px-5 py-3.5">Campaign</th>
                    <th className="px-5 py-3.5">Category</th>
                    <th className="px-5 py-3.5">Raised / Goal</th>
                    <th className="px-5 py-3.5">Disbursed</th>
                    <th className="px-5 py-3.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {allList.map((c) => (
                    <tr key={c.id} className="hover:bg-[#FAF9F7]/60">
                      <td className="px-5 py-4">
                        <p className="font-bold text-[#0E172A]">{c.title}</p>
                        <p className="text-xs text-slate-500">
                          {c.institutionName} • {c.location}
                        </p>
                      </td>
                      <td className="px-5 py-4 text-xs font-semibold text-slate-700">
                        {getCategoryLabel(c.category)}
                      </td>
                      <td className="px-5 py-4 text-xs font-bold text-[#0E172A]">
                        {formatBdt(c.raisedAmountBdt)} /{" "}
                        {formatBdt(c.goalAmountBdt)}
                      </td>
                      <td className="px-5 py-4 text-xs font-bold text-emerald-700">
                        {formatBdt(c.disbursedAmountBdt)}
                      </td>
                      <td className="px-5 py-4">
                        <span
                          className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-bold ${
                            c.status === "APPROVED"
                              ? "bg-emerald-50 text-emerald-700"
                              : c.status === "REJECTED"
                                ? "bg-rose-50 text-rose-700"
                                : "bg-amber-50 text-amber-800"
                          }`}
                        >
                          {c.status.replaceAll("_", " ")}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <SecureDocumentModal
          document={previewDoc}
          token={token}
          viewerLabel={user?.email}
          onClose={() => setPreviewDoc(null)}
        />
      </DashboardShell>
    </ProtectedRoute>
  );
}