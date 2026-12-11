"""Build the national hospital gazetteer from the DGHS-derived facility census (NHFCBD-2025).

Usage (VM):  python scripts/build_gazetteer.py \
    --csv ~/AASTHA/data/external/bd_facility_directory/extracted/NHFCBD-2025.csv \
    --out src/aastha_ml/document_ai/data/hospitals_bd.json
Keeps facility types that issue cost estimates / reports / invoices for fundraising cases.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pandas as pd

KEEP_TYPES = re.compile(
    r"Medical College|District/General Hospital|Special Purpose Hospital|Other Hospital|20-bed Hospital|"
    r"Upazila Health Complex|Private Hospital|NGO Hospital|Consultancy & Diagnostic Center|Chest Disease Clinic|"
    r"Maternal & Child Welfare", re.I)
DROP_NAME = re.compile(r"nursing|office|training|store|warehouse", re.I)


def clean(name: str) -> str:
    name = re.sub(r"\s+", " ", str(name)).strip(" ,.-")
    return name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d = pd.read_csv(Path(a.csv).expanduser())
    d = d[d.Type.str.contains(KEEP_TYPES, na=False) & ~d.Name.str.contains(DROP_NAME, na=False)]
    rows, seen = [], set()
    for r in d.itertuples(index=False):
        name = clean(r.Name)
        key = name.lower()
        if len(name) < 6 or key in seen:
            continue
        seen.add(key)
        bn = getattr(r, "_2", None)  # "Name (Bangla)"
        rows.append({"name": name, "name_bn": clean(bn) if isinstance(bn, str) else None, "type": r.Type,
                     "district": r.District, "private": int(r.Private)})
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"source": "NHFCBD-2025 (Kaggle sanjidh090/nationwide-health-facility-census-bangladesh)",
                               "count": len(rows), "facilities": rows}, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(rows)} facilities -> {out}")
    print(d.Type.value_counts().to_string())


if __name__ == "__main__":
    main()
