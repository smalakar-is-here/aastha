"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Link2,
  Loader2,
  RefreshCw,
  ScanSearch,
  ShieldAlert,
} from "lucide-react";
import { ApiClientError } from "@/lib/api";
import { fetchAnalysis, saveDecision, startAnalysis } from "@/lib/mlApi";
import {
  RISK_LABEL,
  type MlAnalysisView,
  type MlCaseMatch,
  type Outcome,
  type RiskLevel,
} from "@/types/mlAnalysis";

const LEVEL: Record<
  RiskLevel,
  { style: string; icon: typeof CheckCircle2; advice: string }
> = {
  low_concern: {
    style: "bg-emerald-50 text-emerald-800",
    icon: CheckCircle2,
    advice: "Nothing suspicious was found. Still check the documents.",
  },
  review_required: {
    style: "bg-amber-50 text-amber-800",
    icon: AlertTriangle,
    advice: "Something is unclear. Read the points below.",
  },
  high_concern: {
    style: "bg-rose-50 text-rose-700",
    icon: ShieldAlert,
    advice: "Strong contradictions or a suspicious link. Look at it first.",
  },
};

const RELATION: Record<MlCaseMatch["relation"], string> = {
  same_case_consistent: "The same patient again, without contradiction",
  document_reuse: "The same document was used for another patient",
  payment_shared: "The same payment number for another patient",
  payment_redirect: "The same patient, but another payment number",
  similar_text: "The same words in the appeal",
};

const OUTCOMES: { value: Outcome; label: string }[] = [
  { value: "genuine", label: "Genuine" },
  { value: "faulty", label: "Not genuine" },
  { value: "unsure", label: "Can't tell" },
];

const POLL_MS = 5000;

interface Props {
  campaignId: string;
  token: string;
  /** Title of another campaign, if this page knows it. */
  titleOf?: (campaignId: string) => string | undefined;
}

function messageOf(err: unknown): string {
  return err instanceof ApiClientError
    ? err.message
    : "The automatic check could not be loaded.";
}

/** The answer of the ML service for one campaign. It is advice: approving and rejecting work with or without it. */
export default function MlAnalysisPanel({ campaignId, token, titleOf }: Props) {
  const [view, setView] = useState<MlAnalysisView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const [busy, setBusy] = useState(false);
  const [bangla, setBangla] = useState(false);

  const [editing, setEditing] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [wrong, setWrong] = useState<string[]>([]);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      try {
        const next = await fetchAnalysis(campaignId, token);
        if (stopped) return;
        setView(next);
        setError(null);
        if (next.state === "WAITING" || next.state === "RUNNING") {
          timer = setTimeout(() => void load(), POLL_MS);
        }
      } catch (err) {
        if (!stopped) setError(messageOf(err));
      }
    }

    void load();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [campaignId, token, round]);

  async function run(action: () => Promise<MlAnalysisView>) {
    setBusy(true);
    setError(null);
    try {
      setView(await action());
      return true;
    } catch (err) {
      setError(messageOf(err));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function analyzeAgain() {
    if (await run(() => startAnalysis(campaignId, token))) {
      setRound((n) => n + 1);
    }
  }

  async function save() {
    if (!outcome) return;
    if (await run(() => saveDecision(campaignId, outcome, wrong, token))) {
      setEditing(false);
    }
  }

  function edit() {
    setOutcome(view?.decision?.outcome ?? null);
    setWrong(view?.decision?.wrongSignals ?? []);
    setEditing(true);
  }

  const result = view?.result ?? null;
  const decision = view?.decision ?? null;
  const asking = result !== null && (editing || decision === null);
  const level = result ? LEVEL[result.risk_level] : null;
  const LevelIcon = level?.icon;
  const radioName = `outcome-${campaignId}`;

  return (
    <section
      aria-label="Automatic check"
      className="mt-5 rounded-2xl border border-slate-200 bg-white p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-1.5 text-xs font-bold text-[#0E172A]">
          <ScanSearch className="h-4 w-4 text-[#2563EB]" aria-hidden />
          Automatic Check
        </p>
        {result && result.signals.length > 0 && (
          <button
            type="button"
            onClick={() => setBangla((b) => !b)}
            className="rounded-full border border-slate-300 px-3 py-1 text-[11px] font-semibold text-[#0E172A] hover:bg-[#FAF9F7]"
          >
            {bangla ? "Show in English" : "বাংলায় দেখুন"}
          </button>
        )}
      </div>

      <div aria-live="polite">
        {error && (
          <p className="mt-2 text-xs text-rose-700">
            {error}{" "}
            <button
              type="button"
              onClick={() => setRound((n) => n + 1)}
              className="font-bold underline"
            >
              Try again
            </button>
          </p>
        )}

        {!view && !error && (
          <p className="mt-2 text-xs text-slate-500">Loading…</p>
        )}

        {(view?.state === "WAITING" || view?.state === "RUNNING") && (
          <p className="mt-2 flex items-center gap-2 text-xs text-slate-600">
            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden />
            The documents are being checked. You can already start your review.
          </p>
        )}

        {(view?.state === "NONE" || view?.state === "FAILED") && (
          <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-600">
            <span>
              {view.state === "NONE"
                ? "This appeal has not been checked automatically."
                : `Not checked automatically. ${view.error ?? ""}`}
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={() => void analyzeAgain()}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 px-3 py-1.5 text-[11px] font-bold text-[#0E172A] hover:bg-[#FAF9F7] disabled:opacity-50"
            >
              <RefreshCw className="h-3 w-3" aria-hidden />
              {view.state === "NONE" ? "Check now" : "Check again"}
            </button>
          </div>
        )}

        {result && level && LevelIcon && (
          <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-slate-700">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 font-bold ${level.style}`}
            >
              <LevelIcon className="h-3.5 w-3.5" aria-hidden />
              {RISK_LABEL[result.risk_level]}
            </span>
            {level.advice}
          </p>
        )}
      </div>

      {result && result.signals.length > 0 && (
        <ul className="mt-3 space-y-2">
          {result.signals.map((signal, i) => (
            <li
              key={`${signal.code}-${i}`}
              className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1.5 rounded-xl bg-[#FAF9F7] px-3.5 py-2.5 text-xs leading-relaxed text-slate-800"
            >
              <span lang={bangla ? "bn" : "en"} className="min-w-0 flex-1 basis-64">
                {bangla ? signal.message_bn : signal.message_en}
              </span>
              {asking && (
                <label className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 text-[11px] text-slate-600">
                  <input
                    type="checkbox"
                    checked={wrong.includes(signal.code)}
                    onChange={(e) =>
                      setWrong((codes) =>
                        e.target.checked
                          ? [...codes, signal.code]
                          : codes.filter((c) => c !== signal.code)
                      )
                    }
                  />
                  This is wrong
                </label>
              )}
              {!asking && decision?.wrongSignals.includes(signal.code) && (
                <span className="text-[11px] text-slate-500">
                  Marked as wrong
                </span>
              )}
            </li>
          ))}
        </ul>
      )}

      {result && result.case_matches.length > 0 && (
        <div className="mt-3">
          <p className="text-[11px] font-bold text-[#0E172A]">
            Linked appeals
          </p>
          <ul className="mt-1.5 space-y-1.5">
            {result.case_matches.map((match) => (
              <li
                key={`${match.campaign_id}-${match.relation}`}
                className="flex items-start gap-1.5 text-xs text-slate-700"
              >
                <Link2
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#2563EB]"
                  aria-hidden
                />
                <span className="min-w-0 break-words">
                  <strong>
                    {titleOf?.(match.campaign_id) ?? match.campaign_id}
                  </strong>
                  : {RELATION[match.relation] ?? match.relation}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {result && (
        <div className="mt-4 border-t border-slate-100 pt-3">
          {asking ? (
            <fieldset disabled={busy}>
              <legend className="text-xs font-bold text-[#0E172A]">
                What did you find out?
              </legend>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Save this before you approve or reject. It shows how often the
                automatic check is right.
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                {OUTCOMES.map((o) => (
                  <label
                    key={o.value}
                    className={`cursor-pointer rounded-full border px-3.5 py-1.5 text-xs font-semibold has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-[#2563EB] ${
                      outcome === o.value
                        ? "border-[#0E172A] bg-[#0E172A] text-white"
                        : "border-slate-300 bg-white text-[#0E172A] hover:bg-[#FAF9F7]"
                    }`}
                  >
                    <input
                      type="radio"
                      name={radioName}
                      value={o.value}
                      checked={outcome === o.value}
                      onChange={() => setOutcome(o.value)}
                      className="sr-only"
                    />
                    {o.label}
                  </label>
                ))}
                <button
                  type="button"
                  disabled={!outcome || busy}
                  onClick={() => void save()}
                  className="rounded-full bg-[#2563EB] px-4 py-1.5 text-xs font-bold text-white hover:bg-[#1D4ED8] disabled:opacity-50"
                >
                  {busy ? "Saving…" : "Save finding"}
                </button>
              </div>
            </fieldset>
          ) : (
            <p className="flex flex-wrap items-center gap-2 text-xs text-slate-700">
              <CheckCircle2
                className="h-3.5 w-3.5 text-emerald-600"
                aria-hidden
              />
              <span>
                Your finding is saved:{" "}
                <strong>
                  {OUTCOMES.find((o) => o.value === decision?.outcome)?.label}
                </strong>
              </span>
              <button
                type="button"
                onClick={edit}
                className="font-semibold text-[#2563EB] underline"
              >
                Change
              </button>
            </p>
          )}
          <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
            {result.disclaimer}
          </p>
        </div>
      )}
    </section>
  );
}
