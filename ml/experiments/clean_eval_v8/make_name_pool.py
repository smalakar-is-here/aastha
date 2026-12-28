"""First and last names with their real spellings in both scripts, for the benchmark of paper version 8.

Source: English and Bangla labels of 7,402 persons in Wikidata (CC0). Only the half that was held back from tuning the name
comparison is used (names_v8/names_eval.py). Two-word names are split into first and last word; the words of different
persons are combined later, so no generated name stands for a real person.
A pair of spellings is kept if it occurs at least twice, or if both words occur in no other pair. This drops wrong pairs
(a person listed under different names) without using any measure of similarity.
Usage: python make_name_pool.py wd_names.csv name_pool.json
"""
import collections, csv, hashlib, json, re, sys, unicodedata

LAT = {"md", "mohammad", "muhammad", "mohammed", "dr", "mst", "mrs", "mr", "prof"}
BAN = {"মোঃ", "মো", "মোহাম্মদ", "মুহাম্মদ", "মোহাম্মাদ", "মুহাম্মাদ", "ডা", "ডাঃ", "ড", "ডঃ", "মোছাঃ"}
rows = [r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8")) if re.search(r"[A-Za-z]", r["en"]) and re.search(r"[\u0980-\u09ff]", r["bn"]) and "(" not in r["en"] + r["bn"]]
held = [r for r in rows if int(hashlib.sha1(r["p"].encode()).hexdigest(), 16) % 2 == 1]
pairs, used = [collections.Counter(), collections.Counter()], 0
for r in held:
    e = [w for w in r["en"].replace(".", " ").split() if w.lower() not in LAT]
    b = [w for w in unicodedata.normalize("NFC", r["bn"]).replace(".", " ").split() if w not in BAN]
    if len(e) == len(b) == 2 and all(re.fullmatch(r"[A-Z][a-z]{2,}", w) for w in e) and all(re.fullmatch(r"[\u0980-\u09ff]{2,}", w) for w in b):
        used += 1
        for k in (0, 1):
            pairs[k][(b[k], e[k])] += 1
out = {"persons": used}
for k, name in enumerate(("first", "last")):
    nb, ne = collections.Counter(b for b, _ in pairs[k]), collections.Counter(e for _, e in pairs[k])
    keep = sorted((b, e, n) for (b, e), n in pairs[k].items() if n >= 2 or (nb[b] == 1 and ne[e] == 1))
    out[name] = keep
    print(name, "kept", len(keep), "of", len(pairs[k]), "pairs;", sum(n for *_, n in keep), "of", used, "persons; Bangla words", len({b for b, *_ in keep}), "English words", len({e for _, e, _ in keep}))
json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
