"""Look for give-away signals: a code that fires on (nearly) every case of one fault and never elsewhere,
although it does not describe that fault. Usage: python check_markers.py block.pkl [...]"""
import collections
import pickle
import sys

EXPECTED = {"HOSPITAL_MISMATCH", "AMOUNT_EXCEEDS_EVIDENCE", "PATIENT_NAME_MISMATCH", "DIAGNOSIS_MISMATCH"}
rows, rel = [], collections.Counter()
for p in sys.argv[1:]:
    b = pickle.load(open(p, "rb"))
    rows += b["campaigns"]
    rel.update(b["relations"][k] for k in b["y"])
print(len(rows), "campaigns,", sum(r["faulty"] for r in rows), "faulty | pairs:", dict(rel))
print("languages", dict(collections.Counter(r["lang"] for r in rows)))
groups = collections.defaultdict(list)
for r in rows:
    groups[r["faults"][0] if r["faults"] else ("honest repeat" if r["link_type"] == "repeat_campaign" else "honest new")].append(r)
codes = sorted({c for r in rows for c in r["signals"]})
print(f"{'group':20s}{'n':>5s} " + " ".join(f"{c[:14]:>14s}" for c in codes) + "   docs")
for g, v in sorted(groups.items()):
    print(f"{g:20s}{len(v):5d} " + " ".join(f"{sum(c in r['signals'] for r in v) / len(v):14.2f}" for c in codes) + f"   {sum(r['n_docs'] for r in v) / len(v):.2f}")
for c in codes:
    hit = [r for r in rows if c in r["signals"]]
    prec = sum(r["faulty"] for r in hit) / len(hit)
    print(f"{c:26s} fires {len(hit):4d}  faulty among them {prec:.2f}" + ("   <-- CHECK: marker" if prec > 0.98 and c not in EXPECTED else ""))
print("honest irregularities", dict(collections.Counter(h for r in rows for h in r["honest"])))
ok = collections.defaultdict(lambda: collections.Counter())
for r in rows:
    ok[r["lang"]]["n"] += 1
    ok[r["lang"]].update(k for k, v in r["ok"].items() if v)
print("claim extraction", {l: {k: round(v / c["n"], 3) for k, v in c.items() if k != "n"} for l, c in ok.items()})
