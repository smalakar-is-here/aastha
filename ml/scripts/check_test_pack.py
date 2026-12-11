"""Run every file in the test pack through the service code and compare with the expected values.
Usage: python scripts/check_test_pack.py <pack_dir>   (writes <pack_dir>/check.json)"""
import base64, json, sys
from pathlib import Path
from PIL import Image
from aastha_ml.common.schemas import CampaignIn, DocumentIn
from aastha_ml.document_ai import handwriting, ocr
from aastha_ml.document_ai.extract import extract_fields
from aastha_ml.pipeline import Analyzer

pack = Path(sys.argv[1]); man = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
res = {"bills": [], "medicine": [], "words": [], "scenarios": []}
for b in man["bills"]:
    text, conf = ocr.ocr_image(Image.open(pack / b["file"]))
    f = extract_fields(text); e = b["expected"]
    got = {"hospital": f.hospital, "amount": f.amount_bdt, "name": f.patient_name}
    res["bills"].append({"file": b["file"], "hospital_ok": f.hospital == e["hospital"], "amount_ok": f.amount_bdt == e["amount"], "got": got, "expected": e})
for m in man["medicine_crops"]:
    top = handwriting.classify_medicines([Image.open(pack / m["file"])], 5)[0]
    names = [t["name"] if isinstance(t, dict) else t[0] for t in top]
    res["medicine"].append({"file": m["file"], "top1_ok": names[0] == m["expected"], "top5_ok": m["expected"] in names, "top5": names})
for w in man["word_crops"]:
    r = handwriting.read_words([Image.open(pack / w["file"])])[0]
    txt = r["text"] if isinstance(r, dict) else getattr(r, "text", str(r))
    res["words"].append({"file": w["file"], "read": txt, "expected": w["expected"], "exact": txt.lower() == w["expected"].lower()})
for s in man["scenarios"]:
    img = base64.b64encode((pack / s["bill"]).read_bytes()).decode()
    out = Analyzer().analyze(CampaignIn(campaign_id="t", source="aastha", text=s["text"], payment_number=s["payment"],
                             documents=[DocumentIn(doc_id="bill", doc_type="cost_estimate", image_b64=img)]), register=False)
    res["scenarios"].append({"name": s["name"], "level": out.risk_level.value, "score": out.risk_score, "signals": [x.code for x in out.signals]})
(pack / "check.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"bills_hospital": sum(x["hospital_ok"] for x in res["bills"]), "bills_amount": sum(x["amount_ok"] for x in res["bills"]),
                  "med_top1": sum(x["top1_ok"] for x in res["medicine"]), "med_top5": sum(x["top5_ok"] for x in res["medicine"]),
                  "words_exact": sum(x["exact"] for x in res["words"])}))
for s in res["scenarios"]: print(s)
for b in res["bills"]:
    if not (b["hospital_ok"] and b["amount_ok"]): print("BILL MISS", b)
for w in res["words"]: print("word", w["expected"], "->", w["read"])
