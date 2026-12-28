#!/usr/bin/env python3
"""Tests the ML service on real appeals. Two people judge them without knowing the answer of the service. Python only, no packages.

    python pilot.py template                      writes appeals.csv, to be filled in (see README.md)
    python pilot.py score  http://localhost:8000  asks the service about every appeal, keeps the answers in private/
    python pilot.py sheets                        writes reviewer_1.csv and reviewer_2.csv, without names and telephone numbers
    python pilot.py report                        compares: report.md, and disagreements.csv to settle together

Options: --folder (default: this folder's "work"), --key (API key of the service), --seed
"""
from __future__ import annotations

import argparse
import base64
import csv
import importlib.util
import json
import random
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path


def _load(name: str):
    """One file of the package, without its other requirements."""
    path = Path(__file__).resolve().parents[1] / "src/aastha_ml/common" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"pilot_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mask_contacts, stats = _load("text").mask_contacts, _load("stats")
COLUMNS = ["text", "patient_name", "other_names", "hospital", "amount_bdt", "diagnosis", "payment_number", "category", "documents"]
EXAMPLE = ["(invented example, delete this line) My father Abdul Example needs dialysis at Dhaka Medical College Hospital. bKash 01700000000",
           "Abdul Example", "Karim Example", "Dhaka Medical College Hospital", "250000", "Kidney disease", "01700000000", "medical", "estimate.jpg:cost_estimate; report.pdf:diagnostic_report"]
VERDICTS = ("genuine", "faulty", "unsure")
DOC_TYPES = ("cost_estimate", "diagnostic_report", "prescription", "invoice", "id_document", "other")


# ---------- files ----------
def read_csv(path: Path) -> list[dict]:
    """Also as Excel saves it: with a mark at the start, or with semicolons."""
    if not path.exists():
        sys.exit(f"{path} is missing.")
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        sys.exit(f"{path.name} is not saved as UTF-8, so Bangla letters are lost. In Excel choose 'CSV UTF-8' when saving.")
    head = text.split("\n", 1)[0]
    rows = csv.DictReader(text.splitlines(keepends=True), delimiter=";" if head.count(";") > head.count(",") else ",")
    return [{(k or "").strip(): (v or "").strip() for k, v in r.items() if isinstance(v, str) or v is None} for r in rows]


def write_csv(path: Path, columns: list[str], rows: list[list]) -> None:
    def safe(x):  # Excel would run a cell that starts like a formula
        return "'" + x if isinstance(x, str) and x[:1] in "=+-@\t\r" and x else x

    with path.open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([columns, *[[safe(x) for x in r] for r in rows]])


def appeals(folder: Path) -> list[dict]:
    """With their numbers A001, A002 ... : the line in appeals.csv."""
    rows = read_csv(folder / "appeals.csv")
    if missing := set(COLUMNS) - set(rows[0] if rows else {}):
        sys.exit(f"appeals.csv has no column {', '.join(sorted(missing))}.")
    rows = [r | {"number": f"A{i:03d}"} for i, r in enumerate(rows, 1)]
    return [r for r in rows if r["text"] and not r["text"].startswith("(invented example")]


def documents(row: dict) -> list[tuple[str, str]]:
    """[(file, type)] from "estimate.jpg:cost_estimate; report.pdf"."""
    out = []
    for part in filter(None, (x.strip() for x in row["documents"].split(";"))):
        file, _, kind = part.partition(":")
        if (kind := kind.strip() or "other") not in DOC_TYPES:
            sys.exit(f"{row['number']}: unknown kind of document {kind!r}. Use one of: {', '.join(DOC_TYPES)}")
        out.append((file.strip(), kind))
    return out


# ---------- 1. the answers of the service ----------
def call(url: str, key: str | None, method: str = "GET", body: dict | None = None) -> dict:
    head = {"Content-Type": "application/json"} | ({"X-API-Key": key} if key else {})
    r = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, head, method=method)
    with urllib.request.urlopen(r, timeout=600) as x:
        return json.loads(x.read() or b"{}")


def request(row: dict, folder: Path) -> dict:
    files = []
    for i, (name, kind) in enumerate(documents(row), 1):
        path = (folder / "files" / name).resolve()
        if not path.is_file() or (folder / "files").resolve() not in path.parents:
            sys.exit(f"{row['number']}: the file files/{name} is missing.")
        files.append({"doc_id": f"{row['number']}-{i}", "doc_type": kind, "image_b64": base64.b64encode(path.read_bytes()).decode()})
    amount = re.sub(r"[^\d.]", "", unicodedata.normalize("NFKC", row["amount_bdt"]).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")))
    body = {"campaign_id": f"pilot-{row['number']}", "source": "facebook", "category": row["category"] or "medical", "text": row["text"],
            "patient_name": row["patient_name"], "hospital": row["hospital"], "amount_bdt": float(amount) if amount else None,
            "diagnosis": row["diagnosis"], "payment_number": row["payment_number"], "documents": files}
    return {k: v for k, v in body.items() if v not in ("", None)}


def score(folder: Path, base: str, key: str | None) -> None:
    rows = appeals(folder)
    bodies = [request(r, folder) for r in rows]  # first: are all files there?
    health = call(f"{base}/health", None)
    if health["cases_registered"]:
        sys.exit("This service already knows campaigns, and they would change the answers. Start an extra one without a database for this test.")
    if not health["ocr_available"] and any(b["documents"] for b in bodies if "documents" in b):
        sys.exit("This service cannot read documents (no OCR). Use the published Docker image.")
    answers = {}
    try:
        for row, body in zip(rows, bodies):
            try:
                a = call(f"{base}/v1/analyze/campaign", key, "POST", body)
            except urllib.error.HTTPError as e:
                sys.exit(f"{row['number']}: the service answered {e.code}: {e.read().decode(errors='replace')[:300]}")
            answers[row["number"]] = {"risk_level": a["risk_level"], "risk_score": a["risk_score"], "codes": [s["code"] for s in a["signals"]],
                                      "relations": [m["relation"] for m in a["case_matches"]], "version": health["version"]}
            print(f"{row['number']} done", flush=True)  # not the answer: a reviewer may be watching
    finally:
        for number in answers:  # nothing about real people stays in the service
            call(f"{base}/v1/cases/pilot-{number}", key, "DELETE")
    (folder / "private").mkdir(exist_ok=True)
    (folder / "private/answers.json").write_text(json.dumps(answers, indent=1), encoding="utf-8")
    print(f"{len(answers)} appeals analyzed. Do not open private/ before both reviewers have finished.")


# ---------- 2. sheets for the reviewers ----------
def hide(text: str, names: list[str]) -> str:
    """Without telephone, account and ID numbers, e-mail addresses, links and the given names."""
    text = re.sub(r"(?:https?://|www\.|(?:facebook|fb|m\.me)\S*/)\S+", "[link]", unicodedata.normalize("NFC", text))
    text = mask_contacts(text)
    parts = {p for n in names for p in [n, *n.split()] if len(p) >= 3}
    for p in sorted(parts, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(unicodedata.normalize('NFC', p))}", "[name]", text, flags=re.IGNORECASE)
    return re.sub(r"\[name\](?:\s+\[name\])+", "[name]", text)


def sheets(folder: Path, seed: int) -> None:
    rows = appeals(folder)
    for reviewer in (1, 2):
        path = folder / f"reviewer_{reviewer}.csv"
        if path.exists():
            sys.exit(f"{path.name} exists already and may be filled in. Move it away first.")
        order = rows[:]
        random.Random(seed * 10 + reviewer).shuffle(order)  # not the same order: tired eyes at the end do not hit the same appeals
        write_csv(path, ["number", "text", "hospital", "amount_bdt", "diagnosis", "documents", "verdict", "reason"], [
            [r["number"], hide(r["text"], [r["patient_name"], *re.split(r"[;,]", r["other_names"])]), r["hospital"], r["amount_bdt"], r["diagnosis"],
             "; ".join(f"{r['number']}-{i} ({kind.replace('_', ' ')})" for i, (_, kind) in enumerate(documents(r), 1)), "", ""] for r in order])
    (folder / "private").mkdir(exist_ok=True)
    write_csv(folder / "private/documents.csv", ["document", "file"],
              [[f"{r['number']}-{i}", name] for r in rows for i, (name, _) in enumerate(documents(r), 1)])
    print("reviewer_1.csv and reviewer_2.csv are written. READ THEM before you hand them out: names that are not in the columns "
          "patient_name and other_names are still there.")


# ---------- 3. report ----------
def verdicts(path: Path, column: str, numbers: set[str]) -> dict[str, str]:
    out = {}
    for r in read_csv(path):
        v = r.get(column, "").lower()
        if r.get("number") in numbers and v:
            if v not in VERDICTS:
                sys.exit(f"{path.name}, {r['number']}: {v!r} is not one of {', '.join(VERDICTS)}")
            out[r["number"]] = v
    return out


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Cohen's kappa: agreement beyond chance. None if both always gave one and the same verdict."""
    n = len(pairs)
    same = sum(a == b for a, b in pairs) / n
    chance = sum(sum(a == v for a, _ in pairs) * sum(b == v for _, b in pairs) for v in VERDICTS) / n ** 2
    return None if chance == 1 else (same - chance) / (1 - chance)


def percent(s: dict) -> str:
    return "no cases" if not s["of"] else f"{s['count']} of {s['of']} = {s['share']:.0%} (95% interval {s['low']:.0%} to {s['high']:.0%})"


def report(folder: Path) -> None:
    path = folder / "private/answers.json"
    if not path.exists():
        sys.exit("The answers of the service are missing. Run 'score' first.")
    answers = json.loads(path.read_text(encoding="utf-8"))
    rows = {r["number"]: r for r in appeals(folder) if r["number"] in answers}
    first, second = (verdicts(folder / f"reviewer_{i}.csv", "verdict", set(rows)) for i in (1, 2))
    if missing := [n for n in rows if n not in first or n not in second]:
        sys.exit(f"These appeals have no verdict of both reviewers: {', '.join(missing[:20])}{' ...' if len(missing) > 20 else ''}")
    differ = [n for n in rows if first[n] != second[n]]
    settled_file = folder / "disagreements.csv"
    settled = verdicts(settled_file, "agreed", set(differ)) if settled_file.exists() else {}
    if differ and not settled_file.exists():
        write_csv(settled_file, ["number", "reviewer_1", "reviewer_2", "agreed", "reason"], [[n, first[n], second[n], "", ""] for n in differ])
    truth = {n: first[n] if n not in differ else settled.get(n) for n in rows}
    if still := [n for n in differ if n not in settled]:
        print(f"The reviewers disagree about {len(still)} appeals. Settle them together in disagreements.csv (column agreed), then run this again. "
              "The answers of the service stay hidden until then.")
        return

    def script(n):
        letters = [c for c in rows[n]["text"] if c.isalpha()]
        return "Bangla" if 2 * sum("ঀ" <= c <= "৿" for c in letters) > len(letters) else "Latin"

    k = kappa([(first[n], second[n]) for n in rows])
    known = [n for n in rows if truth[n] != "unsure"]
    lines = ["# Test on real appeals", "",
             f"- ML service {next(iter(answers.values()))['version']}, {len(rows)} appeals: " + ", ".join(f"{sum(t == v for t in truth.values())} {v}" for v in VERDICTS),
             f"- The two reviewers agreed on {len(rows) - len(differ)} of {len(rows)} before they talked" + (f" (Cohen's kappa {k:.2f})" if k is not None else ""),
             "- Unsure appeals are not counted below. The reviewers did not know the answers of the service.", ""]
    names = {"faulty_not_low": "Faulty appeals sent to a person (review or high)", "faulty_missed_as_low": "Faulty appeals missed (low concern)",
             "genuine_flagged_high": "Genuine appeals with high concern (false alarm)", "genuine_low": "Genuine appeals with low concern"}
    for title, group in [("All", known)] + [(s, [n for n in known if script(n) == s]) for s in ("Bangla", "Latin")]:
        a = stats.accuracy([(truth[n], answers[n]["risk_level"]) for n in group])
        lines += [f"## {title} ({len(group)})", "", *[f"- {names[m]}: {percent(a[m])}" for m in names], ""]
    codes = sorted({c for n in known for c in answers[n]["codes"]})
    lines += ["## Signals", "", "| Signal | Faulty appeals | Genuine appeals |", "|---|---|---|"]
    lines += [f"| `{c}` | " + " | ".join(str(sum(truth[n] == t and c in answers[n]["codes"] for n in known)) for t in ("faulty", "genuine")) + " |" for c in codes]
    if min(sum(truth[n] == t for n in known) for t in ("faulty", "genuine")) < 30:
        lines += ["", "**Fewer than 30 faulty or 30 genuine appeals:** the intervals are wide. Report them together with the numbers."]
    (folder / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("report.md is written. It contains no names and no text of an appeal.")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["template", "score", "sheets", "report"])
    p.add_argument("service", nargs="?", default="http://localhost:8000")
    p.add_argument("--folder", type=Path, default=Path(__file__).with_name("work"))
    p.add_argument("--key")
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    if a.step == "template":
        (a.folder / "files").mkdir(parents=True, exist_ok=True)
        if (a.folder / "appeals.csv").exists():
            sys.exit("appeals.csv exists already.")
        write_csv(a.folder / "appeals.csv", COLUMNS, [EXAMPLE])
        print(f"Fill in {a.folder / 'appeals.csv'} and put the documents into {a.folder / 'files'}.")
    elif a.step == "score":
        score(a.folder, a.service.rstrip("/"), a.key)
    elif a.step == "sheets":
        sheets(a.folder, a.seed)
    else:
        report(a.folder)


if __name__ == "__main__":
    main()
