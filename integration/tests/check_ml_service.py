#!/usr/bin/env python3
"""Checks a freshly started ML service the way the website's backend uses it. Python only, no packages.

    python integration/tests/check_ml_service.py [http://localhost:8000] [--save folder]

Start the service again before a second run: it remembers the campaigns of the first one. --save writes the requests and answers.
"""
import base64
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

args = sys.argv[1:]
save = Path(args.pop(args.index("--save") + 1)) if "--save" in args else None
BASE = next((a for a in args if a.startswith("http")), "http://localhost:8000")
HOSPITAL = "Dhaka Medical College Hospital"
BILL = Path(__file__).resolve().parents[2] / "ml/src/aastha_ml/demo/samples/bills/bill_en_clean.jpg"
failed = 0


def call(path, body=None):
    r = urllib.request.Request(BASE + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=180) as x:
            return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}") if e.headers.get_content_type() == "application/json" else {}


def check(name, ok, detail=""):
    global failed
    failed += not ok
    print(("PASS  " if ok else "FAIL  ") + name + (f"   {detail}" if detail else ""), flush=True)


def estimate(name, total, hospital=HOSPITAL, illness="Chronic Kidney Disease"):
    return {"doc_id": "doc-1", "doc_type": "cost_estimate", "text": f"{hospital}\nCOST ESTIMATE\nPatient Name: {name}\nDiagnosis: {illness}\nTotal: Tk {total}"}


def campaign(cid, name, amount, pay, doc, **kw):
    return {"campaign_id": cid, "category": "medical", "text": "আমার বাবা খুব অসুস্থ। কিডনি ডায়ালাইসিসের জন্য সাহায্য প্রয়োজন।", "patient_name": name,
            "hospital": HOSPITAL, "amount_bdt": amount, "payment_number": pay, "documents": [doc]} | kw


def analyze(name, body, level, codes=(), relation=None, path="/v1/analyze/campaign"):
    status, a = call(path, body)
    if status != 200:
        return check(name, False, f"HTTP {status} {a}")
    got, rel = [s["code"] for s in a["signals"]], [m["relation"] for m in a["case_matches"]]
    check(name, a["risk_level"] in level and set(codes) <= set(got) and (relation is None or relation in rel), f"{a['risk_level']} {a['risk_score']} {got} {rel}")
    if save:
        save.mkdir(parents=True, exist_ok=True)
        (save / f"{body['campaign_id']}.json").write_text(json.dumps({"request": f"POST {path}", "body": body, "answer": a}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


for _ in range(300):  # loading the models takes 1 to 3 minutes
    try:
        status, health = call("/health")
        break
    except OSError:
        time.sleep(1)
else:
    sys.exit(f"no service at {BASE}")
print(f"service {health['version']}: OCR {health['ocr_available']}, names {health['ner_available']}, handwriting {health['handwriting']}")
if health["cases_registered"]:
    print("note: the service already knows campaigns, so the expected results may differ")

analyze("honest campaign", campaign("1-honest", "Rafiqul Islam", 250000, "01711000001", estimate("Rafiqul Islam", "2,50,000")), ["low_concern"])
analyze("claims do not fit the document", campaign("2-false-claims", "Salma Khatun", 900000, "01811000002", estimate("Kamal Hossain", "1,50,000"), hospital="Square Hospital"),
        ["high_concern"], ["HOSPITAL_MISMATCH", "PATIENT_NAME_MISMATCH", "AMOUNT_EXCEEDS_EVIDENCE"])
analyze("copied appeal with another payment number", campaign("3-other-payment-number", "Rafiqul Islam", 250000, "01911000003", estimate("Rafiqul Islam", "2,50,000"), source="facebook"),
        ["review_required", "high_concern"], ["PAYMENT_REDIRECT"], "payment_redirect", "/v1/analyze/external-post")
analyze("one payment number for two patients", campaign("4-shared-payment-number", "Nasrin Akter", 300000, "01711000001", estimate("Nasrin Akter", "3,00,000")),
        ["review_required", "high_concern"], ["PAYMENT_SHARED"], "payment_shared")
pdf = base64.b64encode(b"%PDF-1.4\n").decode()
analyze("PDF upload is reported, not a crash", campaign("5-pdf", "Jamal Uddin", 100000, "01611000005", {"doc_id": "doc-1", "doc_type": "invoice", "image_b64": pdf}),
        ["low_concern", "review_required", "high_concern"], ["DOC_UNREADABLE"])
status, a = call("/v2/triage/monce-tri", campaign("6", "Rafiqul Islam", 250000, "01711000001", estimate("Rafiqul Islam", "2,50,000")))
check("/v2/triage/monce-tri refuses a whole campaign", status == 422, f"HTTP {status}")
if health["ocr_available"] and BILL.is_file():
    t = time.time()
    status, a = call("/v1/documents/extract", {"doc_id": "bill", "image_b64": base64.b64encode(BILL.read_bytes()).decode()})
    f = a.get("fields", {})
    check("reads a bill from a picture", status == 200 and f.get("amount_bdt") == 510000 and f.get("patient_name") == "Ayesha Mondal", f"{time.time() - t:.1f} s {f}")
else:
    print("SKIP  reading a picture (no OCR in this service)")
if save:
    (save.parent / "api-contracts" / "openapi-live.json").write_text(json.dumps(call("/openapi.json")[1], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("all checks passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
