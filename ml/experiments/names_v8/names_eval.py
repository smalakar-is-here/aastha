"""Compare name-similarity functions on real English-Bangla name pairs from Wikidata (CC0).

Pairs are split in two halves by a hash of the item id: 'tune' may be looked at, 'test' is scored once at the end.
Negatives: another person with the same last word, with the same first word, and any other person.
Usage: python names_eval.py wd_names.csv tune|test out.json
"""
import csv, hashlib, importlib.util, json, random, re, sys
from collections import defaultdict

path, half, out = sys.argv[1:4]


def module(p, name):
    s = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


old, new = module("names_old.py", "old"), module("names_new.py", "new")
rows = [r for r in csv.DictReader(open(path, encoding="utf-8"))]
rows = [r for r in rows if re.search(r"[A-Za-z]", r["en"]) and re.search(r"[\u0980-\u09ff]", r["bn"]) and "(" not in r["en"] + r["bn"]]
rows = [r for r in rows if (int(hashlib.sha1(r["p"].encode()).hexdigest(), 16) % 2 == 0) == (half == "tune")]
rng = random.Random(0)
first, last = defaultdict(list), defaultdict(list)
for i, r in enumerate(rows):
    w = r["en"].lower().split()
    if len(w) > 1:
        first[w[0]].append(i), last[w[-1]].append(i)
sets = {"same person": [(r["en"], r["bn"]) for r in rows], "same family name": [], "same first name": [], "any other person": []}
for i, r in enumerate(rows):
    w = r["en"].lower().split()
    if len(w) > 1:
        for key, d, k in (("same family name", last, w[-1]), ("same first name", first, w[0])):
            c = [j for j in d[k] if j != i and rows[j]["en"].lower() != r["en"].lower()]
            if c:
                sets[key].append((r["en"], rows[rng.choice(c)]["bn"]))
    j = rng.randrange(len(rows))
    if rows[j]["en"].lower() != r["en"].lower():
        sets["any other person"].append((r["en"], rows[j]["bn"]))
def rates(f):
    return {k: {f"at_least_{t:.2f}": sum(x >= t for x in z) / len(z) for t in (0.75, 0.8)} for k, z in ((k, [f(a, b) for a, b in v]) for k, v in sets.items())}


if len(sys.argv) > 4:  # grid on the tuning half
    assert half == "tune"
    base, best = rates(old.name_similarity), []
    for ws in (0.6, 0.7, 0.8):
        for lo in (0.4, 0.5, 0.55, 0.6, 0.65):
            for hi in (0.85, 0.9, 0.95):
                for wo in (0.0, 0.3, 0.5):
                    new.W_SOUND, new.LOW, new.HIGH, new.WORST = ws, lo, hi, wo
                    new._word_similarity.cache_clear()
                    r = rates(new.name_similarity)
                    ok = all(r[k][t] <= base[k][t] for k in ("same family name", "same first name", "any other person") for t in r[k])
                    best.append((ok, r["same person"]["at_least_0.75"] + r["same person"]["at_least_0.80"], (ws, lo, hi, wo), r))
    best.sort(key=lambda t: (t[0], t[1]), reverse=True)
    for ok, v, p, r in best[:12]:
        print(ok, round(v / 2, 4), p, {k: [round(100 * x, 1) for x in q.values()] for k, q in r.items()})
    print("old", {k: [round(100 * x, 1) for x in q.values()] for k, q in base.items()})
    json.dump([{"admissible": o, "settings": p, "rates": r} for o, _, p, r in best], open(out, "w"), indent=0)
    sys.exit()
res = {"half": half, "pairs": {k: len(v) for k, v in sets.items()}}
for name, m in (("old", old), ("new", new)):
    res[name] = rates(m.name_similarity)
json.dump(res, open(out, "w"), indent=1)
print(json.dumps(res, indent=1))
if half == "tune":
    miss = [(a, b, round(new.name_similarity(a, b), 2)) for a, b in sets["same person"] if new.name_similarity(a, b) < 0.75]
    rng.shuffle(miss)
    print(len(miss), *miss[:45], sep="\n")
    for k in ("same family name", "same first name"):
        bad = [(a, b, round(new.name_similarity(a, b), 2)) for a, b in sets[k] if new.name_similarity(a, b) >= 0.8]
        rng.shuffle(bad)
        print(k, len(bad), *bad[:14], sep="\n")
