#!/usr/bin/env python3
"""Checks a running ML service the way the website's backend uses it. Python only, no packages.

    python integration/tests/check_ml_service.py [http://localhost:8000] [--key API-KEY] [--save folder] [--keep]

It sends some invented campaigns and erases them at the end. --save writes the requests and answers.
To see that a restart forgets nothing: run it with --keep, restart the service, run it with --after-restart.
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
key = args.pop(args.index("--key") + 1) if "--key" in args else None
BASE = next((a for a in args if a.startswith("http")), "http://localhost:8000")
HOSPITAL = "Dhaka Medical College Hospital"
BILL = Path(__file__).resolve().parents[2] / "ml/src/aastha_ml/demo/samples/bills/bill_en_clean.jpg"
PDF = Path(__file__).with_name("bill.pdf")  # the same bill, and an empty second page
failed = 0


def call(path, body=None, method=None, key=key):
    head = {"Content-Type": "application/json"} | ({"X-API-Key": key} if key else {})
    r = urllib.request.Request(BASE + path, json.dumps(body).encode() if body is not None else None, head, method=method)
    try:
        with urllib.request.urlopen(r, timeout=180) as x:
            return x.status, json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}") if e.headers.get_content_type() == "application/json" else {}


def check(name, ok, detail=""):
    global failed
    failed += not ok
    print(("PASS  " if ok else "FAIL  ") + name + (f"   {detail}" if detail else ""), flush=True)


def estimate(name, total, hospital=HOSPITAL, illness="Chronic Kidney Disease"):
    return {"doc_id": "doc-1", "doc_type": "cost_estimate", "text": f"{hospital}\nCOST ESTIMATE\nPatient Name: {name}\nDiagnosis: {illness}\nTotal: Tk {total}"}


def campaign(cid, name, amount, pay, doc, **kw):
    return {"campaign_id": cid, "category": "medical", "text": f"আমার বাবা {name} খুব অসুস্থ। কিডনি ডায়ালাইসিসের জন্য সাহায্য প্রয়োজন।", "patient_name": name,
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
LOW_IF_OLD = ["review_required", "high_concern"] + (["low_concern"] if health["version"] < "0.5" else [])
JOBS = health["version"] >= "0.6"  # background analysis and decisions
NEW = "storage" in health  # 0.4.0 or later: reads PDF files, erases campaigns
print(f"storage {health.get('storage', 'memory')}, API key {'required' if health.get('api_key_required') else 'not required'}")
if health.get("api_key_required"):
    status, _ = call("/v1/models", key="wrong")
    check("a wrong API key is refused", status == 401, f"HTTP {status}")
COPIED = campaign("3-other-payment-number", "Rafiqul Islam", 250000, "01911000003", estimate("Rafiqul Islam", "2,50,000"), source="facebook")


def erase():
    ids = ["1-honest", "2-false-claims", "4-shared-payment-number", "5-pdf"] + ["7-job"] * JOBS
    done = [call(f"/v1/cases/{cid}", method="DELETE")[0] for cid in ids]
    check("erases the campaigns of this check", done == [204] * len(ids), str(done))


if "--after-restart" in args:
    check("the campaigns are still known", health["cases_registered"] >= 4, str(health["cases_registered"]))
    analyze("a copied appeal is found after the restart", COPIED, ["review_required", "high_concern"], ["PAYMENT_REDIRECT"], "payment_redirect", "/v1/analyze/external-post")
    erase()
    sys.exit(bool(failed))
if health["cases_registered"]:
    print("note: the service already knows campaigns, so the expected results may differ")

analyze("honest campaign", campaign("1-honest", "Rafiqul Islam", 250000, "01711000001", estimate("Rafiqul Islam", "2,50,000")), ["low_concern"])
analyze("claims do not fit the document", campaign("2-false-claims", "Salma Khatun", 900000, "01811000002", estimate("Kamal Hossain", "1,50,000"), hospital="Square Hospital"),
        ["high_concern"], ["HOSPITAL_MISMATCH", "PATIENT_NAME_MISMATCH", "AMOUNT_EXCEEDS_EVIDENCE"])
analyze("copied appeal with another payment number", COPIED, ["review_required", "high_concern"], ["PAYMENT_REDIRECT"], "payment_redirect", "/v1/analyze/external-post")
analyze("one payment number for two patients", campaign("4-shared-payment-number", "Nasrin Akter", 300000, "01711000001", estimate("Nasrin Akter", "3,00,000")),
        ["review_required", "high_concern"], ["PAYMENT_SHARED"], "payment_shared")
pdf = base64.b64encode(b"%PDF-1.4\n").decode()
analyze("a damaged PDF is reported, not a crash", campaign("5-pdf", "Jamal Uddin", 100000, "01611000005", {"doc_id": "doc-1", "doc_type": "invoice", "image_b64": pdf}),
        ["low_concern", "review_required", "high_concern"], ["DOC_UNREADABLE"])
analyze("no document at all is never low concern", campaign("6-no-document", "Tareq Barua", 100000, "01511000006", None, documents=[]), LOW_IF_OLD, ["NO_EVIDENCE"], path="/v1/analyze/external-post")
if JOBS:
    body = campaign("7-job", "Farida Parvin", 180000, "01311000007", estimate("Farida Parvin", "1,80,000"))
    status, first = call("/v1/jobs", body)
    job = first
    for _ in range(120):
        if status not in (200, 202) or job["state"] in ("done", "failed"):
            break
        time.sleep(0.5)
        status, (job,) = call(f"/v1/jobs?id={first['job_id']}")
    check("analyzes a campaign in the background", bool(job.get("result")) and job["result"]["campaign_id"] == "7-job", f"HTTP {status} {job.get('state')}")
    decision = {"outcome": "faulty", "wrong_signals": ["PATIENT_NAME_MISMATCH"]}
    status, _ = call("/v1/cases/2-false-claims/decision", decision)
    quality = call("/v1/quality")[1]
    check("takes the decision of a verifier", status == 204 and quality["faulty_not_low"]["count"] >= 1, f"HTTP {status} {quality.get('outcomes')}")
    check("no alarm", quality["alarms"] == [], str(quality["alarms"]))
    if save:
        for name, content in {"7-job": {"request": "POST /v1/jobs", "body": body, "answer": first, "later": f"GET /v1/jobs?id={first['job_id']}", "answer_later": [job]},
                              "8-decision": {"request": "POST /v1/cases/2-false-claims/decision", "body": decision, "answer": None, "later": "GET /v1/quality", "answer_later": quality}}.items():
            (save / f"{name}.json").write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
status, a = call("/v2/triage/monce-tri", campaign("6", "Rafiqul Islam", 250000, "01711000001", estimate("Rafiqul Islam", "2,50,000")))
check("/v2/triage/monce-tri refuses a whole campaign", status == 422, f"HTTP {status}")
if health["ocr_available"] and BILL.is_file():
    for what, file, count in (("a picture", BILL, 1 if NEW else None), ("a PDF", PDF, 2))[:2 if NEW else 1]:
        t = time.time()
        status, a = call("/v1/documents/extract", {"doc_id": "bill", "image_b64": base64.b64encode(file.read_bytes()).decode()})
        f = a.get("fields", {})
        check(f"reads a bill from {what}", status == 200 and f.get("amount_bdt") == 510000 and f.get("patient_name") == "Ayesha Mondal" and a.get("pages_read") == count,
              f"{time.time() - t:.1f} s {f or a}")
else:
    print("SKIP  reading a picture (no OCR in this service)")
if save:
    (save.parent / "api-contracts" / "openapi-live.json").write_text(json.dumps(call("/openapi.json")[1], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
if not NEW:
    print("SKIP  PDF files and erasing (need version 0.4.0). Start this service again before the next check.")
elif "--keep" not in args:
    erase()
print("all checks passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
