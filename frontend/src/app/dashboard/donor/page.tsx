"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  BadgeCheck,
  Bookmark,
  Building2,
  CheckCircle2,
  Clock,
  CreditCard,
  ExternalLink,
  Eye,
  FileCheck2,
  HandHeart,
  Heart,
  KeyRound,
  LayoutDashboard,
  Loader2,
  Lock,
  MapPin,
  Receipt,
  Search,
  ShieldCheck,
  Smartphone,
  UserCircle2,
  Wallet,
  X,
} from "lucide-react";
import ProtectedRoute from "@/components/auth/ProtectedRoute";
import SecureDocumentModal from "@/components/common/SecureDocumentModal";
import DashboardShell, {
  type SidebarNavItem,
} from "@/components/dashboard/DashboardShell";
import { useAuth } from "@/context/AuthContext";
import { ApiClientError } from "@/lib/api";
import {
  confirmDonation,
  disbursementToPreviewDocument,
  fetchApprovedCampaigns,
  fetchCampaignAuditTrail,
  fetchCampaignDisbursements,
  fetchMyDonations,
  formatBdt,
  getCategoryLabel,
  getPaymentMethodLabel,
  initiateDonation,
  resolveMediaUrl,
} from "@/lib/campaignApi";
import type {
  AuditBlock,
  Campaign,
  CampaignCategory,
  Disbursement,
  Donation,
  EvidenceDocument,
  PaymentMethod,
} from "@/types/campaign";

type DonorTab = "overview" | "browse" | "receipts" | "profile";
type CategoryFilter = "ALL" | CampaignCategory;
type CheckoutStage = "select" | "otp" | "confirmed";

const QUICK_AMOUNTS = [500, 1000, 2000, 5000];

function toFriendlyTimelineStep(block: AuditBlock): {
  title: string;
  detail: string;
} {
  switch (block.eventType) {
    case "CAMPAIGN_SUBMITTED":
      return {
        title: "Appeal Submitted by Family / Organizer",
        detail: "Campaign details and BDT goal were submitted for verification.",
      };
    case "EVIDENCE_HASHED":
      return {
        title: "Supporting Hospital / Relief Papers Sealed",
        detail:
          "Original documents were securely verified and locked so no figure can be altered later.",
      };
    case "CAMPAIGN_APPROVED":
      return {
        title: "Verified & Approved by Human Reviewer",
        detail:
          "Institution records were confirmed and the appeal was opened for public support.",
      };
    case "DONATION_RECORDED":
      return {
        title: "Verified Donation Received",
        detail: block.summary,
      };
    case "FUNDS_DISBURSED":
      return {
        title: "Funds Paid Directly Toward Care",
        detail: block.summary,
      };
    case "DISBURSEMENT_RECEIPT_LOCKED":
      return {
        title: "Paid Hospital / Supplier Receipt Locked",
        detail: block.summary,
      };
    default:
      return {
        title: "Verified Platform Update",
        detail: block.summary,
      };
  }
}

export default function DonorDashboardPage() {
  const { user, token } = useAuth();

  const [activeTab, setActiveTab] = useState<DonorTab>("overview");
  const [categoryFilter, setCategoryFilter] = useState<CategoryFilter>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [savedIds, setSavedIds] = useState<string[]>([]);

  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [myDonations, setMyDonations] = useState<Donation[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Silent Pull-to-Refresh refs
  const touchStartYRef = useRef<number | null>(null);
  const pullDistanceRef = useRef(0);
  const [pullIndicator, setPullIndicator] = useState(0);
  const lastWheelRefreshRef = useRef(0);

  // Appeal Modal, Friendly Timeline & Disbursements
  const [selectedAppeal, setSelectedAppeal] = useState<Campaign | null>(null);
  const [trailBlocks, setTrailBlocks] = useState<AuditBlock[]>([]);
  const [trailValid, setTrailValid] = useState(true);
  const [appealDisbursements, setAppealDisbursements] = useState<
    Disbursement[]
  >([]);
  const [loadingModalData, setLoadingModalData] = useState(false);
  const [previewDoc, setPreviewDoc] = useState<EvidenceDocument | null>(null);

  // Live 2-Step Sandbox Checkout State
  const [checkoutStage, setCheckoutStage] = useState<CheckoutStage>("select");
  const [pledgeAmount, setPledgeAmount] = useState<number>(1000);
  const [customAmount, setCustomAmount] = useState<string>("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("BKASH");
  const [payerAccount, setPayerAccount] = useState<string>("");
  const [anonymous, setAnonymous] = useState<boolean>(false);
  const [donorMessage, setDonorMessage] = useState<string>("");
  const [pendingDonation, setPendingDonation] = useState<Donation | null>(null);
  const [confirmedDonation, setConfirmedDonation] = useState<Donation | null>(
    null
  );
  const [sandboxOtp, setSandboxOtp] = useState<string>("123456");
  const [checkoutBusy, setCheckoutBusy] = useState<boolean>(false);
  const [checkoutError, setCheckoutError] = useState<string | null>(null);

  const loadDonorWorkspace = useCallback(
    async (silent = false) => {
      if (silent) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setLoadError(null);
      try {
        const [campRes, donationsRes] = await Promise.all([
          fetchApprovedCampaigns({
            category: categoryFilter,
            q: searchQuery,
          }),
          token ? fetchMyDonations(token) : Promise.resolve([]),
        ]);
        setCampaigns(campRes.campaigns);
        setMyDonations(donationsRes);
      } catch (err) {
        setLoadError(
          err instanceof ApiClientError
            ? err.message
            : "Could not load verified campaigns."
        );
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [categoryFilter, searchQuery, token]
  );

  useEffect(() => {
    const timer = setTimeout(() => {
      void loadDonorWorkspace(false);
    }, 180);
    return () => clearTimeout(timer);
  }, [loadDonorWorkspace]);

  // Facebook-style silent pull-down / overscroll-top refresh
  useEffect(() => {
    function onTouchStart(e: TouchEvent) {
      if (window.scrollY <= 0 && !selectedAppeal && !previewDoc) {
        touchStartYRef.current = e.touches[0]?.clientY ?? null;
      } else {
        touchStartYRef.current = null;
      }
    }

    function onTouchMove(e: TouchEvent) {
      if (touchStartYRef.current === null) return;
      const currentY = e.touches[0]?.clientY ?? touchStartYRef.current;
      const delta = currentY - touchStartYRef.current;
      if (delta > 0 && window.scrollY <= 0) {
        const damped = Math.min(delta * 0.45, 72);
        pullDistanceRef.current = damped;
        setPullIndicator(damped);
      }
    }

    function onTouchEnd() {
      if (pullDistanceRef.current >= 50) {
        void loadDonorWorkspace(true);
      }
      touchStartYRef.current = null;
      pullDistanceRef.current = 0;
      setPullIndicator(0);
    }

    function onWheel(e: WheelEvent) {
      if (
        window.scrollY === 0 &&
        e.deltaY < -55 &&
        !selectedAppeal &&
        !previewDoc &&
        Date.now() - lastWheelRefreshRef.current > 2500
      ) {
        lastWheelRefreshRef.current = Date.now();
        void loadDonorWorkspace(true);
      }
    }

    window.addEventListener("touchstart", onTouchStart, { passive: true });
    window.addEventListener("touchmove", onTouchMove, { passive: true });
    window.addEventListener("touchend", onTouchEnd, { passive: true });
    window.addEventListener("wheel", onWheel, { passive: true });

    return () => {
      window.removeEventListener("touchstart", onTouchStart);
      window.removeEventListener("touchmove", onTouchMove);
      window.removeEventListener("touchend", onTouchEnd);
      window.removeEventListener("wheel", onWheel);
    };
  }, [loadDonorWorkspace, selectedAppeal, previewDoc]);

  function toggleSaved(id: string) {
    setSavedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }

  async function openAppealModal(appeal: Campaign) {
    setSelectedAppeal(appeal);
    setCheckoutStage("select");
    setPledgeAmount(1000);
    setCustomAmount("");
    setPaymentMethod("BKASH");
    setPayerAccount(user?.phone || "");
    setAnonymous(false);
    setDonorMessage("");
    setPendingDonation(null);
    setConfirmedDonation(null);
    setSandboxOtp("123456");
    setCheckoutError(null);

    setLoadingModalData(true);
    setTrailBlocks([]);
    setAppealDisbursements([]);

    try {
      const [trailRes, disbRes] = await Promise.all([
        fetchCampaignAuditTrail(appeal.id),
        fetchCampaignDisbursements(appeal.id),
      ]);
      setTrailBlocks(trailRes.blocks);
      setTrailValid(trailRes.valid);
      setAppealDisbursements(disbRes);
    } catch {
      setTrailBlocks([]);
      setAppealDisbursements([]);
    } finally {
      setLoadingModalData(false);
    }
  }

  const effectiveAmount =
    customAmount.trim() !== "" ? Number(customAmount) : pledgeAmount;

  async function handleInitiateCheckout() {
    if (!token || !selectedAppeal) return;
    if (!Number.isFinite(effectiveAmount) || effectiveAmount < 50) {
      setCheckoutError("Minimum donation is ৳50.");
      return;
    }

    setCheckoutBusy(true);
    setCheckoutError(null);
    try {
      const initiated = await initiateDonation(
        {
          campaignId: selectedAppeal.id,
          amountBdt: effectiveAmount,
          paymentMethod,
          payerAccount: payerAccount.trim() || undefined,
          anonymous,
          donorMessage: donorMessage.trim() || undefined,
        },
        token
      );
      setPendingDonation(initiated);
      setCheckoutStage("otp");
    } catch (err) {
      setCheckoutError(
        err instanceof ApiClientError
          ? err.message
          : "Could not start payment checkout. Please try again."
      );
    } finally {
      setCheckoutBusy(false);
    }
  }

  async function handleConfirmCheckout() {
    if (!token || !pendingDonation || !selectedAppeal) return;
    setCheckoutBusy(true);
    setCheckoutError(null);

    try {
      const completed = await confirmDonation(
        pendingDonation.id,
        { sandboxOtp: sandboxOtp.trim() },
        token
      );
      setConfirmedDonation(completed);
      setCheckoutStage("confirmed");

      // Refresh live campaign totals, donor receipts, and this campaign's audit timeline
      const [campRes, donationsRes, trailRes] = await Promise.all([
        fetchApprovedCampaigns({ category: categoryFilter, q: searchQuery }),
        fetchMyDonations(token),
        fetchCampaignAuditTrail(selectedAppeal.id),
      ]);
      setCampaigns(campRes.campaigns);
      setMyDonations(donationsRes);
      setTrailBlocks(trailRes.blocks);
      setTrailValid(trailRes.valid);

      const refreshedAppeal = campRes.campaigns.find(
        (c) => c.id === selectedAppeal.id
      );
      if (refreshedAppeal) {
        setSelectedAppeal(refreshedAppeal);
      }
    } catch (err) {
      setCheckoutError(
        err instanceof ApiClientError
          ? err.message
          : "Could not verify sandbox payment code."
      );
    } finally {
      setCheckoutBusy(false);
    }
  }

  const totalGivenBdt = myDonations.reduce((acc, d) => acc + d.amountBdt, 0);

  const navItems: SidebarNavItem[] = [
    {
      label: "Overview",
      onClick: () => setActiveTab("overview"),
      icon: LayoutDashboard,
      active: activeTab === "overview",
    },
    {
      label: "Browse Verified Causes",
      onClick: () => setActiveTab("browse"),
      icon: Search,
      active: activeTab === "browse",
      badge: `${campaigns.length}`,
    },
    {
      label: "My Receipts",
      onClick: () => setActiveTab("receipts"),
      icon: Receipt,
      active: activeTab === "receipts",
      badge: myDonations.length > 0 ? `${myDonations.length}` : undefined,
    },
    {
      label: "Public Audit Explorer",
      href: "/audit",
      icon: ShieldCheck,
    },
    {
      label: "Profile & Security",
      onClick: () => setActiveTab("profile"),
      icon: UserCircle2,
      active: activeTab === "profile",
    },
  ];

  const tabHeading: Record<DonorTab, { title: string; subtitle: string }> = {
    overview: {
      title: "Donor Portal",
      subtitle:
        "Support human-verified appeals and track where every taka goes directly inside your workspace",
    },
    browse: {
      title: "Browse Verified Causes",
      subtitle:
        "Live campaigns verified by authorized human reviewers across Bangladesh",
    },
    receipts: {
      title: "My Donation Receipts",
      subtitle:
        "Permanent BDT transaction records linked to Aastha’s public transparency ledger",
    },
    profile: {
      title: "Profile & Account Security",
      subtitle: "Manage your registered Aastha donor details",
    },
  };

  return (
    <ProtectedRoute allowedRoles={["DONOR"]}>
      <DashboardShell
        portalTitle={tabHeading[activeTab].title}
        portalSubtitle={tabHeading[activeTab].subtitle}
        navItems={navItems}
      >
        {(pullIndicator > 8 || refreshing) && (
          <div
            style={{
              height: refreshing ? 44 : pullIndicator,
            }}
            className="mb-3 flex items-center justify-center overflow-hidden transition-all duration-200"
          >
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-white shadow-md ring-1 ring-slate-200">
              <Loader2
                className={`h-4 w-4 text-[#D94E34] ${refreshing ? "animate-spin" : ""}`}
                style={
                  !refreshing
                    ? { transform: `rotate(${pullIndicator * 4}deg)` }
                    : undefined
                }
              />
            </div>
          </div>
        )}

        {loadError && (
          <div className="mb-6 flex items-center justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            <span className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {loadError}
            </span>
            <button
              type="button"
              onClick={() => void loadDonorWorkspace(false)}
              className="rounded-full bg-rose-700 px-3 py-1 text-xs font-bold text-white"
            >
              Retry
            </button>
          </div>
        )}

        {/* TAB 1: OVERVIEW */}
        {activeTab === "overview" && (
          <div className="space-y-8">
            <div className="relative overflow-hidden rounded-[28px] bg-[#0E172A] p-7 text-white shadow-xl sm:p-9">
              <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_85%_20%,_rgba(37,99,235,0.28),_transparent_50%),radial-gradient(circle_at_15%_90%,_rgba(217,78,52,0.22),_transparent_45%)]" />
              <div className="relative z-10 flex flex-col items-start justify-between gap-6 lg:flex-row lg:items-center">
                <div className="max-w-2xl">
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-semibold text-[#93C5FD]">
                    <BadgeCheck className="h-3.5 w-3.5" />
                    Verified Donor Account
                  </span>
                  <h2 className="mt-3 font-[family-name:var(--font-display)] text-2xl font-extrabold sm:text-3xl">
                    Assalamu Alaikum, {user?.fullName}
                  </h2>
                  <p className="mt-2 text-sm leading-relaxed text-slate-300">
                    Every appeal below has been reviewed by an authorized human
                    verifier. Donate via bKash, Nagad, or card and track direct
                    hospital payouts with permanent receipts.
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => setActiveTab("browse")}
                  className="inline-flex shrink-0 items-center gap-2 rounded-full bg-[#D94E34] px-7 py-3.5 text-sm font-bold text-white shadow-lg shadow-[#D94E34]/25 transition-all hover:bg-[#BF3F27]"
                >
                  Browse Verified Causes
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {[
                {
                  label: "Total Given (BDT)",
                  value: formatBdt(totalGivenBdt),
                  sub:
                    myDonations.length > 0
                      ? `Across ${myDonations.length} verified donation(s)`
                      : "Ready for your first contribution",
                  icon: HandHeart,
                  tone: "text-[#D94E34] bg-[#D94E34]/10",
                },
                {
                  label: "Verified Appeals Live",
                  value: `${campaigns.length}`,
                  sub: "Approved by authorized human verifiers",
                  icon: ShieldCheck,
                  tone: "text-[#2563EB] bg-[#2563EB]/10",
                },
                {
                  label: "Saved Causes",
                  value: `${savedIds.length}`,
                  sub: "Bookmarked to follow updates",
                  icon: Bookmark,
                  tone: "text-amber-700 bg-amber-100",
                },
                {
                  label: "Locked Receipts",
                  value: `${myDonations.length}`,
                  sub: "Permanently verifiable on public ledger",
                  icon: Lock,
                  tone: "text-emerald-700 bg-emerald-100",
                },
              ].map((stat) => {
                const Icon = stat.icon;
                return (
                  <div
                    key={stat.label}
                    className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
                  >
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-semibold text-slate-500">
                        {stat.label}
                      </p>
                      <div
                        className={`flex h-9 w-9 items-center justify-center rounded-xl ${stat.tone}`}
                      >
                        <Icon className="h-4 w-4" />
                      </div>
                    </div>
                    <p className="mt-3 font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#0E172A]">
                      {stat.value}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">{stat.sub}</p>
                  </div>
                );
              })}
            </div>

            <div>
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h3 className="font-[family-name:var(--font-display)] text-lg font-extrabold text-[#0E172A]">
                    Live Verified Appeals
                  </h3>
                  <p className="text-xs text-slate-500">
                    Click any appeal to inspect verification certificates,
                    direct hospital payouts, and donate
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveTab("browse")}
                  className="inline-flex items-center gap-1 text-xs font-bold text-[#D94E34] hover:underline"
                >
                  See all ({campaigns.length})
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>

              {loading ? (
                <div className="flex items-center justify-center rounded-2xl border border-slate-200 bg-white py-14">
                  <Loader2 className="h-6 w-6 animate-spin text-[#D94E34]" />
                  <span className="ml-2.5 text-sm text-slate-600">
                    Loading live verified appeals...
                  </span>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3">
                  {campaigns.slice(0, 3).map((appeal) => {
                    const pct = Math.min(
                      100,
                      Math.round(
                        (appeal.raisedAmountBdt / appeal.goalAmountBdt) * 100
                      )
                    );
                    const isSaved = savedIds.includes(appeal.id);

                    return (
                      <div
                        key={appeal.id}
                        className="flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs transition-all hover:-translate-y-0.5 hover:shadow-md"
                      >
                        <div className="relative h-48 w-full overflow-hidden bg-slate-200">
                          <img
                            src={resolveMediaUrl(
                              appeal.coverImageUrl,
                              appeal.category
                            )}
                            alt={appeal.title}
                            className="h-full w-full object-cover"
                          />
                          <div className="absolute inset-0 bg-gradient-to-t from-slate-950/75 via-transparent to-transparent" />
                          <span className="absolute top-3 left-3 inline-flex items-center gap-1 rounded-full bg-[#2563EB] px-2.5 py-1 text-[11px] font-semibold text-white">
                            <BadgeCheck className="h-3.5 w-3.5" />
                            Verified
                          </span>
                          <button
                            type="button"
                            onClick={() => toggleSaved(appeal.id)}
                            aria-label="Save cause"
                            className={`absolute top-3 right-3 flex h-8 w-8 items-center justify-center rounded-full backdrop-blur-sm transition-colors ${
                              isSaved
                                ? "bg-[#D94E34] text-white"
                                : "bg-white/90 text-[#0E172A] hover:bg-white"
                            }`}
                          >
                            <Bookmark
                              className={`h-4 w-4 ${isSaved ? "fill-current" : ""}`}
                            />
                          </button>
                          <p className="absolute bottom-2.5 left-3 flex items-center gap-1 text-xs font-medium text-white">
                            <MapPin className="h-3.5 w-3.5 text-[#EA6A52]" />
                            {appeal.location}
                          </p>
                        </div>

                        <div className="flex flex-1 flex-col justify-between p-5">
                          <div>
                            <span className="text-[11px] font-bold text-[#D94E34]">
                              {appeal.urgencyNote ||
                                getCategoryLabel(appeal.category)}
                            </span>
                            <h4 className="mt-1 font-[family-name:var(--font-display)] text-base font-bold leading-snug text-[#0E172A]">
                              {appeal.title}
                            </h4>
                            <p className="mt-1.5 text-xs text-slate-500">
                              {appeal.institutionName}
                            </p>
                          </div>

                          <div className="mt-4">
                            <div className="flex items-baseline justify-between text-xs">
                              <span className="font-extrabold text-[#0E172A]">
                                {formatBdt(appeal.raisedAmountBdt)}
                              </span>
                              <span className="text-slate-500">
                                of {formatBdt(appeal.goalAmountBdt)} ({pct}%)
                              </span>
                            </div>
                            <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-200/80">
                              <div
                                style={{ width: `${pct}%` }}
                                className="h-full rounded-full bg-gradient-to-r from-[#D94E34] to-[#EA6A52]"
                              />
                            </div>
                            {appeal.disbursedAmountBdt > 0 && (
                              <p className="mt-2 text-[11px] font-semibold text-emerald-700">
                                {formatBdt(appeal.disbursedAmountBdt)} already
                                paid directly toward care
                              </p>
                            )}

                            <button
                              type="button"
                              onClick={() => void openAppealModal(appeal)}
                              className="mt-4 w-full rounded-full bg-[#0E172A] py-2.5 text-xs font-bold text-white transition-colors hover:bg-[#D94E34]"
                            >
                              View Details & Support
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 2: BROWSE VERIFIED CAUSES */}
        {activeTab === "browse" && (
          <div className="space-y-6">
            <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs lg:flex-row lg:items-center">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search by hospital, district, or patient (e.g., Dhaka, Feni, Rajshahi)..."
                  className="w-full rounded-xl border border-slate-200 bg-[#FAF9F7] py-2.5 pr-4 pl-10 text-sm text-[#111827] outline-none transition-colors focus:border-[#0E172A] focus:bg-white"
                />
              </div>

              <div className="flex flex-wrap gap-2">
                {(
                  [
                    { key: "ALL", label: "All Causes" },
                    { key: "MEDICAL", label: "Medical Care" },
                    { key: "DISASTER", label: "Flood & Disaster" },
                    { key: "EMERGENCY", label: "Personal Emergency" },
                  ] as { key: CategoryFilter; label: string }[]
                ).map((tab) => (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => setCategoryFilter(tab.key)}
                    className={`rounded-full px-4 py-2 text-xs font-semibold transition-colors ${
                      categoryFilter === tab.key
                        ? "bg-[#0E172A] text-white"
                        : "border border-slate-200 bg-[#FAF9F7] text-slate-700 hover:border-slate-400"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </div>

            {loading ? (
              <div className="flex items-center justify-center rounded-2xl border border-slate-200 bg-white py-16">
                <Loader2 className="h-6 w-6 animate-spin text-[#D94E34]" />
                <span className="ml-2.5 text-sm text-slate-600">
                  Searching verified appeals...
                </span>
              </div>
            ) : campaigns.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
                <p className="font-[family-name:var(--font-display)] text-base font-bold text-[#0E172A]">
                  No matching verified causes found
                </p>
                <p className="mt-1 text-sm text-slate-500">
                  Try clearing your search or selecting “All Causes”.
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3">
                {campaigns.map((appeal) => {
                  const pct = Math.min(
                    100,
                    Math.round(
                      (appeal.raisedAmountBdt / appeal.goalAmountBdt) * 100
                    )
                  );
                  const isSaved = savedIds.includes(appeal.id);

                  return (
                    <article
                      key={appeal.id}
                      className="flex flex-col overflow-hidden rounded-[22px] border border-slate-200 bg-white shadow-xs transition-all duration-200 hover:-translate-y-1 hover:shadow-lg"
                    >
                      <div className="relative h-52 w-full overflow-hidden bg-slate-200">
                        <img
                          src={resolveMediaUrl(
                            appeal.coverImageUrl,
                            appeal.category
                          )}
                          alt={appeal.title}
                          className="h-full w-full object-cover"
                        />
                        <div className="absolute inset-0 bg-gradient-to-t from-slate-950/75 via-transparent to-transparent" />
                        <span className="absolute top-3.5 left-3.5 rounded-full bg-white/95 px-3 py-1 text-xs font-bold text-[#0E172A]">
                          {getCategoryLabel(appeal.category)}
                        </span>
                        <div className="absolute top-3.5 right-3.5 flex items-center gap-2">
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#2563EB] px-2.5 py-1 text-[11px] font-semibold text-white">
                            <BadgeCheck className="h-3.5 w-3.5" />
                            Verified
                          </span>
                          <button
                            type="button"
                            onClick={() => toggleSaved(appeal.id)}
                            aria-label="Bookmark cause"
                            className={`flex h-7 w-7 items-center justify-center rounded-full transition-colors ${
                              isSaved
                                ? "bg-[#D94E34] text-white"
                                : "bg-white/90 text-[#0E172A]"
                            }`}
                          >
                            <Bookmark
                              className={`h-3.5 w-3.5 ${isSaved ? "fill-current" : ""}`}
                            />
                          </button>
                        </div>
                        <p className="absolute bottom-3 left-3.5 flex items-center gap-1.5 text-xs font-medium text-white">
                          <MapPin className="h-3.5 w-3.5 text-[#EA6A52]" />
                          {appeal.location}
                        </p>
                      </div>

                      <div className="flex flex-1 flex-col justify-between p-6">
                        <div>
                          <span className="text-[11px] font-semibold text-[#D94E34]">
                            {appeal.urgencyNote || appeal.institutionName}
                          </span>
                          <h3 className="mt-1.5 font-[family-name:var(--font-display)] text-lg font-bold leading-snug text-[#0E172A]">
                            {appeal.title}
                          </h3>
                          <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-[#1D4ED8]">
                            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                            Verified by{" "}
                            {appeal.verifiedByName || "Aastha Verifier"}
                          </p>
                        </div>

                        <div className="mt-5">
                          <div className="flex items-baseline justify-between">
                            <span className="font-[family-name:var(--font-display)] text-lg font-extrabold text-[#0E172A]">
                              {formatBdt(appeal.raisedAmountBdt)}
                            </span>
                            <span className="text-xs text-slate-500">
                              goal {formatBdt(appeal.goalAmountBdt)}
                            </span>
                          </div>
                          <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200/80">
                            <div
                              style={{ width: `${pct}%` }}
                              className="h-full rounded-full bg-gradient-to-r from-[#D94E34] to-[#EA6A52]"
                            />
                          </div>
                          <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
                            <span>{appeal.donorCount} supporters</span>
                            <span className="font-semibold text-[#0E172A]">
                              {pct}% funded
                            </span>
                          </div>

                          <button
                            type="button"
                            onClick={() => void openAppealModal(appeal)}
                            className="mt-5 w-full rounded-full bg-[#D94E34] py-2.5 text-xs font-bold text-white transition-colors hover:bg-[#BF3F27]"
                          >
                            View Verification & Donate
                          </button>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* TAB 3: LIVE MY RECEIPTS */}
        {activeTab === "receipts" && (
          <div className="space-y-5">
            {myDonations.length === 0 ? (
              <div className="rounded-[24px] border border-slate-200 bg-white p-8 shadow-xs sm:p-10">
                <div className="mx-auto max-w-lg text-center">
                  <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#F2EFE9] text-[#0E172A]">
                    <Receipt className="h-7 w-7" />
                  </div>
                  <h2 className="mt-4 font-[family-name:var(--font-display)] text-xl font-extrabold text-[#0E172A]">
                    No donation receipts yet
                  </h2>
                  <p className="mt-2 text-sm leading-relaxed text-slate-600">
                    Support any verified appeal using bKash, Nagad, or card—your
                    permanent receipt will lock right here immediately.
                  </p>
                  <button
                    type="button"
                    onClick={() => setActiveTab("browse")}
                    className="mt-6 inline-flex items-center gap-2 rounded-full bg-[#D94E34] px-6 py-3 text-sm font-bold text-white transition-colors hover:bg-[#BF3F27]"
                  >
                    Explore Verified Causes
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-6 py-4 shadow-xs">
                  <div>
                    <p className="text-xs font-semibold text-slate-500">
                      Total Verified Contributions
                    </p>
                    <p className="font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#0E172A]">
                      {formatBdt(totalGivenBdt)}
                    </p>
                  </div>
                  <Link
                    href="/audit"
                    className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 bg-[#FAF9F7] px-4 py-2 text-xs font-bold text-[#0E172A] hover:border-[#0E172A]"
                  >
                    Open Public Audit Explorer
                    <ExternalLink className="h-3.5 w-3.5" />
                  </Link>
                </div>

                <div className="space-y-4">
                  {myDonations.map((donation) => (
                    <div
                      key={donation.id}
                      className="rounded-[22px] border border-slate-200 bg-white p-6 shadow-xs"
                    >
                      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700">
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Verified Receipt
                            </span>
                            <span className="rounded-full bg-[#0E172A] px-3 py-1 font-[family-name:var(--font-mono)] text-xs font-bold text-white">
                              {donation.receiptNumber}
                            </span>
                            <span className="rounded-full bg-[#F2EFE9] px-3 py-1 text-xs font-semibold text-[#0E172A]">
                              {getPaymentMethodLabel(donation.paymentMethod)}
                            </span>
                          </div>

                          <h3 className="mt-3 font-[family-name:var(--font-display)] text-lg font-extrabold text-[#0E172A]">
                            {donation.campaignTitle}
                          </h3>
                          <p className="mt-1 text-xs text-slate-500">
                            {donation.institutionName} •{" "}
                            {donation.campaignLocation}
                          </p>
                          {donation.donorMessage && (
                            <p className="mt-2 rounded-xl bg-[#FAF9F7] px-3.5 py-2 text-xs italic text-slate-600">
                              “{donation.donorMessage}”
                            </p>
                          )}
                        </div>

                        <div className="shrink-0 text-left sm:text-right">
                          <p className="font-[family-name:var(--font-display)] text-2xl font-extrabold text-[#D94E34]">
                            {formatBdt(donation.amountBdt)}
                          </p>
                          <p className="mt-1 text-[11px] text-slate-500">
                            {donation.paidAt
                              ? new Date(donation.paidAt).toLocaleString(
                                  "en-GB",
                                  {
                                    day: "numeric",
                                    month: "short",
                                    year: "numeric",
                                    hour: "2-digit",
                                    minute: "2-digit",
                                  }
                                )
                              : ""}
                          </p>
                          <p className="mt-0.5 text-[11px] text-slate-400">
                            Txn: {donation.transactionId}
                          </p>
                        </div>
                      </div>

                      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
                        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600">
                          <Lock className="h-3.5 w-3.5 text-[#2563EB]" />
                          Permanently locked on Aastha’s public transparency
                          ledger
                        </span>
                        <Link
                          href={`/audit?receipt=${encodeURIComponent(donation.receiptNumber)}`}
                          className="inline-flex items-center gap-1.5 rounded-full bg-[#0E172A] px-4 py-2 text-xs font-bold text-white transition-colors hover:bg-[#2563EB]"
                        >
                          Verify on Public Audit
                          <ExternalLink className="h-3.5 w-3.5" />
                        </Link>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        )}

        {/* TAB 4: PROFILE */}
        {activeTab === "profile" && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs lg:col-span-7">
              <h3 className="font-[family-name:var(--font-display)] text-base font-bold text-[#0E172A]">
                Registered Donor Profile
              </h3>
              <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="rounded-xl bg-[#FAF9F7] p-4">
                  <p className="text-xs text-slate-500">Full Name</p>
                  <p className="mt-1 text-sm font-bold text-[#0E172A]">
                    {user?.fullName}
                  </p>
                </div>
                <div className="rounded-xl bg-[#FAF9F7] p-4">
                  <p className="text-xs text-slate-500">Email Address</p>
                  <p className="mt-1 text-sm font-bold text-[#0E172A]">
                    {user?.email}
                  </p>
                </div>
                <div className="rounded-xl bg-[#FAF9F7] p-4">
                  <p className="text-xs text-slate-500">Bangladesh Mobile</p>
                  <p className="mt-1 text-sm font-bold text-[#0E172A]">
                    {user?.phone || "Not added yet"}
                  </p>
                </div>
                <div className="rounded-xl bg-[#FAF9F7] p-4">
                  <p className="text-xs text-slate-500">Account Role</p>
                  <p className="mt-1 text-sm font-bold text-[#2563EB]">
                    {user?.role}
                  </p>
                </div>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-[#0E172A] p-6 text-white shadow-xs lg:col-span-5">
              <div className="flex items-center gap-2 text-xs font-bold text-[#93C5FD]">
                <ShieldCheck className="h-4 w-4" />
                Account Security
              </div>
              <h3 className="mt-3 font-[family-name:var(--font-display)] text-lg font-bold">
                Your session is protected
              </h3>
              <ul className="mt-4 space-y-3 text-xs text-slate-300">
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                  Encrypted password protection
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                  Protected donor session
                </li>
                <li className="flex items-center gap-2">
                  <Clock className="h-4 w-4 shrink-0 text-[#EA6A52]" />
                  Member since{" "}
                  {user?.createdAt
                    ? new Date(user.createdAt).toLocaleDateString("en-GB", {
                        day: "numeric",
                        month: "short",
                        year: "numeric",
                      })
                    : "Today"}
                </li>
              </ul>
            </div>
          </div>
        )}

        {/* APPEAL DETAILS, DIRECT PAYOUTS & LIVE BDT CHECKOUT MODAL */}
        {selectedAppeal && (
          <div
            role="dialog"
            aria-modal="true"
            onClick={() => setSelectedAppeal(null)}
            className="fixed inset-0 z-50 flex items-center justify-center bg-[#0B1222]/75 p-4 backdrop-blur-xs"
          >
            <div
              onClick={(e) => e.stopPropagation()}
              className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-[28px] border border-slate-200 bg-white shadow-2xl"
            >
              <div className="relative h-56 w-full bg-slate-200">
                <img
                  src={resolveMediaUrl(
                    selectedAppeal.coverImageUrl,
                    selectedAppeal.category
                  )}
                  alt={selectedAppeal.title}
                  className="h-full w-full object-cover"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-[#0E172A] via-[#0E172A]/35 to-transparent" />
                <button
                  type="button"
                  onClick={() => setSelectedAppeal(null)}
                  aria-label="Close modal"
                  className="absolute top-4 right-4 flex h-9 w-9 items-center justify-center rounded-full bg-black/50 text-white hover:bg-black/75"
                >
                  <X className="h-5 w-5" />
                </button>
                <div className="absolute right-6 bottom-4 left-6 text-white">
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#2563EB] px-2.5 py-0.5 text-[11px] font-bold">
                    <BadgeCheck className="h-3.5 w-3.5" />
                    Verified by {selectedAppeal.verifiedByName || "Verifier"}
                  </span>
                  <h3 className="mt-2 font-[family-name:var(--font-display)] text-xl font-extrabold leading-snug">
                    {selectedAppeal.title}
                  </h3>
                </div>
              </div>

              <div className="space-y-6 p-6 sm:p-7">
                {/* Live Fund Flow Summary (Raised -> Paid Directly -> Escrow) */}
                <div className="grid grid-cols-3 gap-3 rounded-2xl bg-[#FAF9F7] p-4 text-center">
                  <div>
                    <p className="text-[11px] font-semibold text-slate-500">
                      Total Raised
                    </p>
                    <p className="mt-0.5 font-[family-name:var(--font-display)] text-base font-extrabold text-[#0E172A]">
                      {formatBdt(selectedAppeal.raisedAmountBdt)}
                    </p>
                  </div>
                  <div className="border-x border-slate-200 px-2">
                    <p className="text-[11px] font-semibold text-slate-500">
                      Paid to Care
                    </p>
                    <p className="mt-0.5 font-[family-name:var(--font-display)] text-base font-extrabold text-emerald-700">
                      {formatBdt(selectedAppeal.disbursedAmountBdt)}
                    </p>
                  </div>
                  <div>
                    <p className="text-[11px] font-semibold text-slate-500">
                      Held in Escrow
                    </p>
                    <p className="mt-0.5 font-[family-name:var(--font-display)] text-base font-extrabold text-[#2563EB]">
                      {formatBdt(
                        Math.max(
                          0,
                          selectedAppeal.raisedAmountBdt -
                            selectedAppeal.disbursedAmountBdt
                        )
                      )}
                    </p>
                  </div>
                </div>

                {/* LIVE 2-STEP BDT DONATION CHECKOUT */}
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
                  {checkoutStage === "select" && (
                    <>
                      <div className="flex items-center justify-between">
                        <p className="text-sm font-extrabold text-[#0E172A]">
                          Support This Verified Appeal
                        </p>
                        <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-bold text-emerald-700">
                          BDT Sandbox Ready
                        </span>
                      </div>

                      {checkoutError && (
                        <div className="mt-3 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
                          <AlertCircle className="h-4 w-4 shrink-0" />
                          <span>{checkoutError}</span>
                        </div>
                      )}

                      <div className="mt-3 grid grid-cols-4 gap-2">
                        {QUICK_AMOUNTS.map((amt) => (
                          <button
                            key={amt}
                            type="button"
                            onClick={() => {
                              setPledgeAmount(amt);
                              setCustomAmount("");
                              setCheckoutError(null);
                            }}
                            className={`rounded-xl py-2.5 text-xs font-bold transition-colors ${
                              customAmount === "" && pledgeAmount === amt
                                ? "bg-[#0E172A] text-white"
                                : "border border-slate-200 bg-[#FAF9F7] text-[#0E172A] hover:border-slate-400"
                            }`}
                          >
                            {formatBdt(amt)}
                          </button>
                        ))}
                      </div>

                      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <div>
                          <label className="block text-[11px] font-bold text-slate-600">
                            Or Custom Amount (BDT)
                          </label>
                          <input
                            type="number"
                            min={50}
                            step={50}
                            value={customAmount}
                            onChange={(e) => {
                              setCustomAmount(e.target.value);
                              setCheckoutError(null);
                            }}
                            placeholder="e.g., 1500"
                            className="mt-1 w-full rounded-xl border border-slate-200 bg-[#FAF9F7] px-3.5 py-2 text-xs font-semibold text-[#0E172A] outline-none focus:border-[#0E172A] focus:bg-white"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-bold text-slate-600">
                            {paymentMethod === "CARD"
                              ? "Card Last 4 / Reference"
                              : `${getPaymentMethodLabel(paymentMethod)} Mobile Number`}
                          </label>
                          <input
                            type="text"
                            value={payerAccount}
                            onChange={(e) => setPayerAccount(e.target.value)}
                            placeholder={
                              paymentMethod === "CARD"
                                ? "4242"
                                : "01712345678"
                            }
                            className="mt-1 w-full rounded-xl border border-slate-200 bg-[#FAF9F7] px-3.5 py-2 text-xs font-semibold text-[#0E172A] outline-none focus:border-[#0E172A] focus:bg-white"
                          />
                        </div>
                      </div>

                      <div className="mt-3 grid grid-cols-3 gap-2">
                        {(
                          [
                            { id: "BKASH", label: "bKash", icon: Smartphone },
                            { id: "NAGAD", label: "Nagad", icon: Wallet },
                            { id: "CARD", label: "Card", icon: CreditCard },
                          ] as const
                        ).map((method) => {
                          const Icon = method.icon;
                          return (
                            <button
                              key={method.id}
                              type="button"
                              onClick={() => setPaymentMethod(method.id)}
                              className={`inline-flex items-center justify-center gap-1.5 rounded-xl border py-2.5 text-xs font-bold transition-colors ${
                                paymentMethod === method.id
                                  ? "border-[#D94E34] bg-[#D94E34]/10 text-[#D94E34]"
                                  : "border-slate-200 bg-[#FAF9F7] text-slate-600 hover:border-slate-300"
                              }`}
                            >
                              <Icon className="h-3.5 w-3.5" />
                              {method.label}
                            </button>
                          );
                        })}
                      </div>

                      <div className="mt-3 space-y-2.5">
                        <input
                          type="text"
                          maxLength={280}
                          value={donorMessage}
                          onChange={(e) => setDonorMessage(e.target.value)}
                          placeholder="Add a short prayer or note of support (optional)..."
                          className="w-full rounded-xl border border-slate-200 bg-[#FAF9F7] px-3.5 py-2 text-xs text-[#0E172A] outline-none focus:border-[#0E172A] focus:bg-white"
                        />
                        <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-600">
                          <input
                            type="checkbox"
                            checked={anonymous}
                            onChange={(e) => setAnonymous(e.target.checked)}
                            className="h-4 w-4 rounded border-slate-300 accent-[#0E172A]"
                          />
                          Hide my name publicly (your personal receipt still
                          stays in My Receipts)
                        </label>
                      </div>

                      <button
                        type="button"
                        disabled={checkoutBusy}
                        onClick={() => void handleInitiateCheckout()}
                        className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-full bg-[#D94E34] py-3 text-sm font-bold text-white shadow-md shadow-[#D94E34]/20 transition-colors hover:bg-[#BF3F27] disabled:opacity-60"
                      >
                        {checkoutBusy ? (
                          <>
                            <Loader2 className="h-4 w-4 animate-spin" />
                            Opening {getPaymentMethodLabel(paymentMethod)}{" "}
                            Gateway...
                          </>
                        ) : (
                          <>
                            <Heart className="h-4 w-4" />
                            Give{" "}
                            {formatBdt(
                              Number.isFinite(effectiveAmount)
                                ? effectiveAmount
                                : 0
                            )}{" "}
                            via {getPaymentMethodLabel(paymentMethod)}
                          </>
                        )}
                      </button>
                    </>
                  )}

                  {checkoutStage === "otp" && pendingDonation && (
                    <div className="space-y-4">
                      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                        <div className="flex items-center gap-2">
                          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#D94E34]/10 text-[#D94E34]">
                            <KeyRound className="h-4 w-4" />
                          </div>
                          <div>
                            <p className="text-sm font-extrabold text-[#0E172A]">
                              {getPaymentMethodLabel(
                                pendingDonation.paymentMethod
                              )}{" "}
                              Sandbox Confirmation
                            </p>
                            <p className="text-[11px] text-slate-500">
                              Ref: {pendingDonation.transactionId} •{" "}
                              {pendingDonation.payerAccountMasked}
                            </p>
                          </div>
                        </div>
                        <p className="font-[family-name:var(--font-display)] text-lg font-extrabold text-[#D94E34]">
                          {formatBdt(pendingDonation.amountBdt)}
                        </p>
                      </div>

                      {checkoutError && (
                        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
                          <AlertCircle className="h-4 w-4 shrink-0" />
                          <span>{checkoutError}</span>
                        </div>
                      )}

                      <div>
                        <label className="block text-xs font-bold text-[#0E172A]">
                          Enter Sandbox Verification Code (Any 4–6 digits, e.g.,
                          123456)
                        </label>
                        <input
                          type="text"
                          maxLength={6}
                          value={sandboxOtp}
                          onChange={(e) => setSandboxOtp(e.target.value)}
                          className="mt-1.5 w-full rounded-xl border border-slate-300 bg-[#FAF9F7] px-4 py-3 text-center font-[family-name:var(--font-mono)] text-lg font-bold tracking-[0.35em] text-[#0E172A] outline-none focus:border-[#0E172A] focus:bg-white"
                        />
                      </div>

                      <div className="flex gap-2.5">
                        <button
                          type="button"
                          disabled={checkoutBusy}
                          onClick={() => {
                            setCheckoutStage("select");
                            setCheckoutError(null);
                          }}
                          className="rounded-full border border-slate-300 px-5 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
                        >
                          Back
                        </button>
                        <button
                          type="button"
                          disabled={checkoutBusy}
                          onClick={() => void handleConfirmCheckout()}
                          className="inline-flex flex-1 items-center justify-center gap-2 rounded-full bg-emerald-600 py-2.5 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
                        >
                          {checkoutBusy ? (
                            <>
                              <Loader2 className="h-4 w-4 animate-spin" />
                              Locking Receipt...
                            </>
                          ) : (
                            <>
                              <CheckCircle2 className="h-4 w-4" />
                              Confirm Payment
                            </>
                          )}
                        </button>
                      </div>
                    </div>
                  )}

                  {checkoutStage === "confirmed" && confirmedDonation && (
                    <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5 text-center">
                      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-600 text-white">
                        <CheckCircle2 className="h-6 w-6" />
                      </div>
                      <h4 className="mt-3 font-[family-name:var(--font-display)] text-lg font-extrabold text-[#0E172A]">
                        Thank you! Your {formatBdt(confirmedDonation.amountBdt)}{" "}
                        donation is locked.
                      </h4>
                      <p className="mt-1 text-xs text-slate-600">
                        Your receipt has been saved to{" "}
                        <strong>My Receipts</strong> and anchored permanently to
                        Aastha’s public audit ledger.
                      </p>

                      <div className="mt-4 inline-flex items-center gap-2 rounded-xl bg-[#0E172A] px-4 py-2 font-[family-name:var(--font-mono)] text-xs font-bold text-white">
                        <Receipt className="h-3.5 w-3.5 text-[#EA6A52]" />
                        Receipt: {confirmedDonation.receiptNumber}
                      </div>

                      <div className="mt-5 flex flex-wrap items-center justify-center gap-2.5">
                        <Link
                          href={`/audit?receipt=${encodeURIComponent(confirmedDonation.receiptNumber)}`}
                          className="inline-flex items-center gap-1.5 rounded-full bg-[#2563EB] px-5 py-2 text-xs font-bold text-white hover:bg-[#1D4ED8]"
                        >
                          Verify on Public Audit
                          <ExternalLink className="h-3.5 w-3.5" />
                        </Link>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedAppeal(null);
                            setActiveTab("receipts");
                          }}
                          className="rounded-full border border-slate-300 bg-white px-5 py-2 text-xs font-bold text-[#0E172A] hover:bg-slate-50"
                        >
                          Open My Receipts
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {/* Appeal Story */}
                <p className="text-sm leading-relaxed text-slate-700">
                  {selectedAppeal.summary}
                </p>

                {selectedAppeal.verifierNote && (
                  <div className="flex items-start gap-3 rounded-2xl border border-blue-100 bg-blue-50/70 p-4">
                    <Building2 className="mt-0.5 h-5 w-5 shrink-0 text-[#2563EB]" />
                    <div>
                      <p className="text-xs font-bold text-[#0E172A]">
                        Verified Directly with {selectedAppeal.institutionName}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-600">
                        {selectedAppeal.verifierNote}
                      </p>
                    </div>
                  </div>
                )}

                {/* Direct Verified Payouts to Hospital / Relief Suppliers */}
                <div>
                  <p className="flex items-center gap-1.5 text-xs font-bold tracking-wider text-slate-500 uppercase">
                    <Building2 className="h-4 w-4 text-emerald-600" />
                    Direct Payouts & Paid Bills ({appealDisbursements.length})
                  </p>
                  {loadingModalData ? (
                    <div className="mt-2 flex items-center gap-2 text-xs text-slate-500">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-[#D94E34]" />
                      Loading payout records...
                    </div>
                  ) : appealDisbursements.length === 0 ? (
                    <p className="mt-2 rounded-xl bg-[#FAF9F7] px-3.5 py-3 text-xs text-slate-600">
                      Collected funds are safely held in escrow until the first
                      verified hospital or supplier payout is issued.
                    </p>
                  ) : (
                    <div className="mt-3 space-y-2.5">
                      {appealDisbursements.map((d) => {
                        const receiptPreviewDoc =
                          disbursementToPreviewDocument(d);
                        return (
                          <div
                            key={d.id}
                            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200/70 bg-emerald-50/40 px-4 py-3"
                          >
                            <div>
                              <p className="text-xs font-bold text-[#0E172A]">
                                {formatBdt(d.amountBdt)} paid to{" "}
                                {d.recipientName}
                              </p>
                              <p className="mt-0.5 text-[11px] text-slate-600">
                                {d.purpose} • Ref: {d.transferReference}
                              </p>
                            </div>
                            {receiptPreviewDoc ? (
                              <button
                                type="button"
                                onClick={() => setPreviewDoc(receiptPreviewDoc)}
                                className="inline-flex items-center gap-1.5 rounded-lg bg-[#0E172A] px-3 py-1.5 text-[11px] font-bold text-white hover:bg-[#2563EB]"
                              >
                                <Eye className="h-3.5 w-3.5" />
                                View Paid Bill
                              </button>
                            ) : (
                              <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-[10px] font-bold text-emerald-800">
                                Transfer Verified ✓
                              </span>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Privacy-Protected Verified Document Certificates */}
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="flex items-center gap-1.5 text-xs font-bold tracking-wider text-slate-500 uppercase">
                      <FileCheck2 className="h-4 w-4 text-[#2563EB]" />
                      Verified Documents on File (
                      {selectedAppeal.documents.length})
                    </p>
                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500">
                      <Lock className="h-3 w-3 text-[#2563EB]" />
                      Protected for Patient Privacy
                    </span>
                  </div>

                  {selectedAppeal.documents.length === 0 ? (
                    <p className="mt-2 rounded-xl bg-[#FAF9F7] px-3.5 py-3 text-xs text-slate-600">
                      Institutional records have been verified directly by{" "}
                      {selectedAppeal.verifiedByName}.
                    </p>
                  ) : (
                    <div className="mt-3 space-y-2">
                      {selectedAppeal.documents.map((doc) => (
                        <div
                          key={doc.id}
                          className="flex items-center justify-between gap-3 rounded-xl border border-slate-200/80 bg-[#FAF9F7] px-4 py-3"
                        >
                          <div className="flex min-w-0 items-center gap-2.5">
                            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                            <div className="min-w-0">
                              <p className="truncate text-xs font-bold text-[#0E172A]">
                                {doc.originalFileName}
                              </p>
                              <p className="text-[11px] text-slate-500">
                                Checked by{" "}
                                {selectedAppeal.verifiedByName ||
                                  "Authorized Verifier"}
                              </p>
                            </div>
                          </div>
                          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-700">
                            <ShieldCheck className="h-3 w-3" />
                            Verified
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Human-Friendly Verification & Money Timeline */}
                <div className="rounded-2xl border border-slate-200 bg-[#FAF9F7] p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="flex items-center gap-1.5 text-xs font-bold text-[#0E172A]">
                      <ShieldCheck className="h-4 w-4 text-[#2563EB]" />
                      Verification & Fund Activity
                    </p>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                        trailValid
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-rose-100 text-rose-700"
                      }`}
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      {trailValid
                        ? "All Records Verified & Unchanged"
                        : "Under Review"}
                    </span>
                  </div>

                  {loadingModalData ? (
                    <div className="mt-3 flex items-center gap-2 text-xs text-slate-500">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-[#D94E34]" />
                      Loading verification history...
                    </div>
                  ) : (
                    <ol className="mt-4 space-y-3 border-l-2 border-[#2563EB]/25 pl-4">
                      {trailBlocks.map((block) => {
                        const friendly = toFriendlyTimelineStep(block);
                        return (
                          <li key={block.id} className="relative">
                            <span className="absolute top-1 -left-[21px] h-2.5 w-2.5 rounded-full bg-[#2563EB] ring-4 ring-[#FAF9F7]" />
                            <div className="flex flex-wrap items-baseline justify-between gap-1">
                              <p className="text-xs font-bold text-[#0E172A]">
                                {friendly.title}
                              </p>
                              <span className="text-[11px] text-slate-400">
                                {new Date(block.createdAt).toLocaleDateString(
                                  "en-GB",
                                  {
                                    day: "numeric",
                                    month: "short",
                                    year: "numeric",
                                  }
                                )}
                              </span>
                            </div>
                            <p className="mt-0.5 text-xs leading-relaxed text-slate-600">
                              {friendly.detail}
                            </p>
                          </li>
                        );
                      })}
                    </ol>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Watermarked Paid Hospital/Relief Bill Viewer */}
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