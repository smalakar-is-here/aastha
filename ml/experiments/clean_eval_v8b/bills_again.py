"""Paper version 8: the 240 bills of version 7, same OCR texts, read again by the rules of the corrected service. Nothing is tuned.

  python bills_again.py bills_0.json OUT      -> OUT/bills_0.json, for bill_eval.py sum and bill_steps.py
"""
import json, os, sys
import bill_eval as B

rows, old = json.load(open(sys.argv[1], encoding="utf-8")), 0
changed = {}
for x in rows:
    new = {"ocr": B.E.score(x["text"], x["truth"]), "oracle": B.E.score(x["gt"], x["truth"]), "plain_amount": B.plain_amount(x["text"]) == x["truth"]["amount"]}
    for k in ("hospital", "name", "amount"):
        if bool(new["ocr"][k]) != bool(x["ocr"][k]):
            changed.setdefault(k, []).append((x["lang"], x["quality"], x["i"], bool(x["ocr"][k]), bool(new["ocr"][k])))
    x.update(new)
os.makedirs(sys.argv[2], exist_ok=True)
json.dump(rows, open(f"{sys.argv[2]}/bills_0.json", "w", encoding="utf-8"), ensure_ascii=False)
print("changed results (before, now):", changed or "none")
