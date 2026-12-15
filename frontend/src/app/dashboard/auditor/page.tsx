"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  FileCheck2,
  LayoutDashboard,
  Link2,
  Loader2,
  Lock,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import ProtectedRoute from "@/components/auth/ProtectedRoute";
import DashboardShell, {
  type SidebarNavItem,
} from "@/components/dashboard/DashboardShell";
import { useAuth } from "@/context/AuthContext";
import { ApiClientError } from "@/lib/api";
import {
  fetchAllCampaignsForStaff,
  fetchFullAuditChain,
  formatBdt,
  getCategoryLabel,
} from "@/lib/campaignApi";
import type { AuditChainResponse, Campaign } from "@/types/campaign";

type AuditorTab = "chain" | "campaigns";

export default function AuditorDashboardPage() {
  const { user, token } = useAuth();

  const [activeTab, setActiveTab] = useState<AuditorTab>("chain");
  const [chain, setChain] = useState<AuditChainResponse | null>(null);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAuditData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [chainRes, campRes] = await Promise.all([
        fetchFullAuditChain(),
        fetchAllCampaignsForStaff(token),
      ]);
      setChain(chainRes);
      setCampaigns(campRes.campaigns);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Could not load audit ledger."
      );
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadAuditData();
  }, [loadAuditData]);

  const totalDocs = campaigns.reduce((acc, c) => acc + c.documents.length, 0);

  const navItems: SidebarNavItem[] = [
    {
      label: "Hash-Chained Ledger",
      onClick: () => setActiveTab("chain"),
      icon: LayoutDashboard,
      active: activeTab === "chain",
      badge: `${chain?.totalBlocks ?? 0}`,
    },
    {
      label: "Campaign Registry",
      onClick: () => setActiveTab("campaigns"),
      icon: FileCheck2,
      active: activeTab === "campaigns",
      badge: `${campaigns.length}`,
    },
  ];

  return (
    <ProtectedRoute allowedRoles={["AUDITOR"]}>
      <DashboardShell
        portalTitle="Independent Auditor Console"
        portalSubtitle="Verify end-to-end SHA-256 chain integrity across all submissions, documents, and approvals"
        navItems={navItems}
      >
        {/* Top Banner */}
        <div className="mb-7 flex flex-col justify-between gap-5 rounded-[26px] bg-[#0E172A] p-7 text-white shadow-lg lg:flex-row lg:items-center sm:p-8">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" />
              Read-Only Independent Auditor
            </span>
            <h2 className="mt-3 font-[family-name:var(--font-display)] text-2xl font-extrabold sm:text-3xl">
              {user?.fullName}
            </h2>
            <p className="mt-1.5 max-w-2xl text-sm text-slate-300">
              Recompute every SHA-256 block link in real time to guarantee no
              campaign record or evidence document has been tampered with.
            </p>
          </div>

          <button
            type="button"
            onClick={() => void loadAuditData()}
            disabled={loading}
            className="inline-flex w-fit items-center gap-2 rounded-full bg-[#2563EB] px-5 py-3 text-xs font-bold text-white hover:bg-[#1D4ED8] disabled:opacity-60"
          >
            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <RefreshCw className="h-4 w-4" />
            )}
            Re-Verify Hash Chain Now
          </button>
        </div>

        {error && (
          <div className="mb-6 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {/* Integrity KPI Cards */}
        <div className="mb-7 grid grid-cols-1 gap-5 sm:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-slate-500">
                Chain Integrity Status
              </p>
              <div
                className={`flex h-9 w-9 items-center justify-center rounded-xl ${
                  chain?.valid !== false
                    ? "bg-emerald-50 text-emerald-600"
                    : "bg-rose-50 text-rose-600"
                }`}
              >
                {chain?.valid !== false ? (
                  <Lock className="h-4 w-4" />
                ) : (
                  <AlertTriangle className="h-4 w-4" />
                )}
              </div>
            </div>
            <p
              className={`mt-3 font-[family-name:var(--font-display)] text-2xl font-extrabold ${
                chain?.valid !== false ? "text-emerald-600" : "text-rose-600"
              }`}
            >
              {loading
                ? "Checking..."
                : chain?.valid
                  ? "100% Intact"
                  : "TAMPERED"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {chain?.message || "Verifying SHA-256 block hashes..."}
            </p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-slate-500">
                Sealed Audit Blocks
              </p>
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50 text-[#2563EB]">
                <Activity className="h-4 w-4" />
              </div>
            </div>
            <p className="mt-3 font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#0E172A]">
              {chain?.totalBlocks ?? 0}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Append-only linked audit entries
            </p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-slate-500">
                Hashed Evidence Files
              </p>
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#F2EFE9] text-[#0E172A]">
                <FileCheck2 className="h-4 w-4" />
              </div>
            </div>
            <p className="mt-3 font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#0E172A]">
              {totalDocs}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Across {campaigns.length} tracked appeals
            </p>
          </div>
        </div>

        {/* TAB 1: LIVE HASH CHAIN BLOCKS */}
        {activeTab === "chain" && (
          <div className="space-y-3">
            {loading ? (
              <div className="flex items-center justify-center rounded-2xl border border-slate-200 bg-white py-16">
                <Loader2 className="h-6 w-6 animate-spin text-[#2563EB]" />
                <span className="ml-2.5 text-sm text-slate-600">
                  Verifying hash chain...
                </span>
              </div>
            ) : (
              [...(chain?.blocks ?? [])].reverse().map((block) => (
                <div
                  key={block.id}
                  className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="rounded-lg bg-[#0E172A] px-2.5 py-1 font-[family-name:var(--font-mono)] text-xs font-bold text-white">
                        Block #{block.blockIndex}
                      </span>
                      <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-bold text-[#1D4ED8]">
                        {block.eventType.replaceAll("_", " ")}
                      </span>
                      <span className="text-xs font-medium text-slate-500">
                        {block.actorEmail} ({block.actorRole})
                      </span>
                    </div>
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {new Date(block.createdAt).toLocaleString("en-GB")}
                    </span>
                  </div>

                  <p className="mt-3 text-sm font-semibold text-[#0E172A]">
                    {block.summary}
                  </p>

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
                </div>
              ))
            )}
          </div>
        )}

        {/* TAB 2: ALL CAMPAIGNS */}
        {activeTab === "campaigns" && (
          <div className="overflow-hidden rounded-[24px] border border-slate-200 bg-white shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-[#FAF9F7] text-xs font-bold text-slate-600 uppercase">
                  <tr>
                    <th className="px-5 py-3.5">Appeal</th>
                    <th className="px-5 py-3.5">Category</th>
                    <th className="px-5 py-3.5">Raised / Goal</th>
                    <th className="px-5 py-3.5">Status</th>
                    <th className="px-5 py-3.5">Verifier</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {campaigns.map((c) => (
                    <tr key={c.id} className="hover:bg-[#FAF9F7]/60">
                      <td className="px-5 py-4">
                        <p className="font-bold text-[#0E172A]">{c.title}</p>
                        <p className="text-xs text-slate-500">
                          {c.institutionName}
                        </p>
                      </td>
                      <td className="px-5 py-4 text-xs font-semibold text-slate-700">
                        {getCategoryLabel(c.category)}
                      </td>
                      <td className="px-5 py-4 text-xs font-bold text-[#0E172A]">
                        {formatBdt(c.raisedAmountBdt)} /{" "}
                        {formatBdt(c.goalAmountBdt)}
                      </td>
                      <td className="px-5 py-4 text-xs font-bold text-slate-700">
                        {c.status.replaceAll("_", " ")}
                      </td>
                      <td className="px-5 py-4 text-xs text-slate-600">
                        {c.verifiedByName || "Pending"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </DashboardShell>
    </ProtectedRoute>
  );
}