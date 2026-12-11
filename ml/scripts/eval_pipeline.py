"""Generate a synthetic dataset, run the full pipeline on it, and report metrics.

Usage (on the VM):  python scripts/eval_pipeline.py --n 1000 --seed 7 --out ~/AASTHA/results/eval_v0
Writes: dataset.jsonl, predictions.jsonl, metrics.json, report.md
"""
from __future__ import annotations

import os

os.environ.setdefault("AASTHA_OCR_BACKEND", "none")  # linking/consistency eval; OCR is benchmarked in eval_ocr.py

import argparse  # noqa: E402
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

from rapidfuzz import fuzz

from aastha_ml.common.schemas import CampaignIn, RiskLevel
from aastha_ml.pipeline import MODEL_VERSIONS, Analyzer
from aastha_ml.synth.generator import Generator, write_jsonl

FAULT_TO_SIGNAL = {
    "hospital_mismatch": "HOSPITAL_MISMATCH",
    "amount_inflated": "AMOUNT_EXCEEDS_EVIDENCE",
    "name_mismatch": "PATIENT_NAME_MISMATCH",
    "diagnosis_mismatch": "DIAGNOSIS_MISMATCH",
    "doc_reuse": "DOCUMENT_REUSED",
    "payment_shared": "PAYMENT_SHARED",
    "duplicate_appeal": "PAYMENT_REDIRECT",  # re-post of the same patient with a swapped payment number
}


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3), "tp": tp, "fp": fp, "fn": fn}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    camps = Generator(seed=a.seed).dataset(a.n)
    write_jsonl(camps, out / "dataset.jsonl")

    an = Analyzer()
    preds, t0 = [], time.time()
    for c in camps:
        res = an.analyze(CampaignIn(**c.to_api()))
        preds.append((c, res))
    secs = time.time() - t0

    # ---- per-fault signal detection ----
    per = {}
    for fault, code in FAULT_TO_SIGNAL.items():
        tp = sum(1 for c, r in preds if fault in c.faults and code in {s.code for s in r.signals})
        fp = sum(1 for c, r in preds if fault not in c.faults and code in {s.code for s in r.signals})
        fn = sum(1 for c, r in preds if fault in c.faults and code not in {s.code for s in r.signals})
        per[fault] = prf(tp, fp, fn)

    # ---- campaign-level triage (faulty -> review/high, clean -> low) ----
    flagged = lambda r: r.risk_level != RiskLevel.low  # noqa: E731
    tp = sum(1 for c, r in preds if c.faults and flagged(r))
    fp = sum(1 for c, r in preds if not c.faults and flagged(r))
    fn = sum(1 for c, r in preds if c.faults and not flagged(r))
    tn = sum(1 for c, r in preds if not c.faults and not flagged(r))
    triage = prf(tp, fp, fn) | {"tn": tn, "false_positive_rate": round(fp / (fp + tn), 3) if fp + tn else 0.0}

    # ---- legitimate repeat campaigns: linked but NOT penalized ----
    reps = [(c, r) for c, r in preds if c.link_type == "repeat_campaign"]
    repeat = {
        "n": len(reps),
        "linked_correctly": sum(1 for c, r in reps if any(m.campaign_id in c.linked_to for m in r.case_matches)),
        "wrongly_flagged": sum(1 for c, r in reps if flagged(r)),
    }

    # ---- claim field extraction accuracy (by language) ----
    fx = defaultdict(Counter)
    for c, r in preds:
        if not c.truth:
            continue
        lang, f = c.language, r.claim_fields
        fx[lang]["n"] += 1
        fx[lang]["hospital"] += f.hospital == c.truth["hospital"]
        fx[lang]["amount"] += bool(f.amount_bdt) and abs(f.amount_bdt - c.truth["amount"]) < 1
        fx[lang]["illness"] += f.diagnosis == c.truth["illness"]
        nm = f.patient_name or ""
        fx[lang]["name"] += max(fuzz.ratio(nm, c.truth["name_en"]), fuzz.ratio(nm, c.truth["name_bn"])) >= 90
        fx[lang]["phone"] += bool(f.phone_hmac)
    extraction = {lang: {k: round(v / cnt["n"], 3) for k, v in cnt.items() if k != "n"} | {"n": cnt["n"]}
                  for lang, cnt in fx.items()}

    metrics = {
        "model_versions": MODEL_VERSIONS, "n_campaigns": len(camps), "seed": a.seed,
        "fault_counts": dict(Counter(f for c in camps for f in c.faults)),
        "clean_campaigns": sum(1 for c in camps if not c.faults),
        "risk_level_counts": dict(Counter(r.risk_level.value for _, r in preds)),
        "triage": triage, "per_fault": per, "repeat_campaigns": repeat, "extraction": extraction,
        "throughput_campaigns_per_sec": round(len(camps) / secs, 1),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    with (out / "predictions.jsonl").open("w", encoding="utf-8") as f:
        for c, r in preds:
            f.write(json.dumps({"campaign_id": c.campaign_id, "faults": c.faults, "link_type": c.link_type,
                                "risk_level": r.risk_level.value, "risk_score": r.risk_score,
                                "signals": [s.code for s in r.signals],
                                "matches": [m.model_dump() for m in r.case_matches],
                                "claim_fields": r.claim_fields.model_dump(), "truth": c.truth},
                               ensure_ascii=False) + "\n")

    lines = [f"# Pipeline evaluation ({MODEL_VERSIONS['extractor']}, {MODEL_VERSIONS['matcher']})", "",
             f"{len(camps)} synthetic campaigns, seed {a.seed}. {metrics['clean_campaigns']} clean.", "",
             "## Triage (faulty campaign -> Review/High)",
             f"precision {triage['precision']} · recall {triage['recall']} · F1 {triage['f1']} · "
             f"false-positive rate on clean {triage['false_positive_rate']}", "",
             "## Per fault", "| fault | P | R | F1 | n |", "|---|---|---|---|---|"]
    lines += [f"| {k} | {v['precision']} | {v['recall']} | {v['f1']} | {v['tp'] + v['fn']} |" for k, v in per.items()]
    lines += ["", f"## Legit repeat campaigns: {repeat}", "", "## Extraction accuracy by language",
              "| lang | n | hospital | amount | illness | name | phone |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {l} | {v['n']} | {v['hospital']} | {v['amount']} | {v['illness']} | {v['name']} | {v['phone']} |"
              for l, v in extraction.items()]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
