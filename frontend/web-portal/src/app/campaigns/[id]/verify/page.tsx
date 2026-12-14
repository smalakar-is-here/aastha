import Link from "next/link";
import { CampaignVerificationCard } from "@/components/CampaignVerificationCard";
import { MilestoneEscrowTracker } from "@/components/MilestoneEscrowTracker";
import {
  DEMO_CAMPAIGN_IDS,
  getCampaignVerification,
} from "@/lib/aasthaApi";

export interface VerifyCampaignPageProps {
  params: Promise<{ id: string }>;
  searchParams?: Promise<{ mock?: string }>;
}

export default async function VerifyCampaignPage({
  params,
  searchParams,
}: VerifyCampaignPageProps) {
  const { id } = await params;
  const resolvedSearch = searchParams ? await searchParams : {};
  const forceMock = resolvedSearch.mock === "true" || resolvedSearch.mock === "1";

  const summary = await getCampaignVerification(id, {
    mockMode: forceMock ? true : undefined,
    fallbackToMock: true,
  });

  return (
    <main className="min-h-screen bg-slate-100/70 pb-16">
      {/* Top Bar */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-600 text-xs font-bold text-white">
                আ
              </span>
              <span className="text-base font-bold tracking-tight text-slate-900">
                AASTHA <span className="font-normal text-slate-500">v0.2.0</span>
              </span>
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                Verification &amp; Transparency Portal
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              UIU CSE Software Engineering Lab · Group 7 (Team Anirban)
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              className={`rounded-full px-2.5 py-1 font-semibold ${
                summary.data_source === "live"
                  ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                  : "bg-amber-50 text-amber-900 ring-1 ring-amber-200"
              }`}
            >
              {summary.data_source === "live"
                ? "Live Spring Boot /api/v2"
                : "Offline Demo Mock Mode"}
            </span>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <div className="mx-auto max-w-5xl space-y-6 px-4 pt-6 sm:px-6">
        {/* Offline Demo Campaign Switcher */}
        <nav
          aria-label="Demo campaign verification presets"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs"
        >
          <span className="font-medium text-slate-600">
            Inspect Verification Scenario:
          </span>
          <div className="flex flex-wrap gap-2">
            {DEMO_CAMPAIGN_IDS.map((demoId) => {
              const isCurrent = demoId === summary.campaign_id;
              return (
                <Link
                  key={demoId}
                  href={`/campaigns/${encodeURIComponent(demoId)}/verify${
                    forceMock ? "?mock=true" : ""
                  }`}
                  className={`rounded-lg px-3 py-1.5 font-mono font-medium transition ${
                    isCurrent
                      ? "bg-slate-900 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {demoId}
                </Link>
              );
            })}
          </div>
        </nav>

        {/* AI Triage, Evidence Breakdown, HMAC & CW-ALG Card */}
        <CampaignVerificationCard summary={summary} />

        {/* On-Chain Milestone Escrow & Donor Protection Tracker */}
        <MilestoneEscrowTracker escrow={summary.escrow} />
      </div>
    </main>
  );
}
