"""Smoke test for a running Aastha ML container (stdlib only, so it runs on a bare VM).

  python3 smoke_test.py [base_url]     default http://127.0.0.1:18000
Checks: /health (OCR, NER, handwriting available), /docs, /v1/models, /demo, campaign analysis with NER,
document extraction, handwriting (real DHP test image, label "Dancel"). Exit code 1 on any failure.
"""
import base64
import json
import os
import sys
import time
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18000"
HERE = os.path.dirname(os.path.abspath(__file__))
fails = []


def req(path, body=None, timeout=300):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(BASE + path, data, {"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        raw = resp.read()
        return resp.status, (json.loads(raw) if resp.headers.get_content_type() == "application/json" else raw)


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  {detail}" if detail else ""), flush=True)
    if not cond:
        fails.append(name)


t0 = time.time()
while True:
    try:
        st, h = req("/health", timeout=5)
        break
    except Exception:
        if time.time() - t0 > 600:
            print("FAIL service did not come up in 10 min"); sys.exit(1)
        time.sleep(5)
print(f"up after {time.time() - t0:.0f}s: {h}")
check("health ocr", h.get("ocr_available") is True)
check("health ner", h.get("ner_available") is True)
check("health handwriting", all(h.get("handwriting", {}).values()), str(h.get("handwriting")))
check("docs", req("/docs")[0] == 200)
st, mv = req("/v1/models")
check("models", st == 200 and mv.get("ner") != "off" and mv.get("handwriting") != "off", str(mv))
check("demo", req("/demo/")[0] == 200)

camp = {"campaign_id": "smoke-1", "text": "আমার ভাই রফিকুল ইসলাম খুব অসুস্থ। তিনি এখন একটি হাসপাতালে ভর্তি। চিকিৎসার খরচ ২,৫০,০০০ টাকা। বিকাশ: 01711000000",
        "documents": [{"doc_id": "d1", "doc_type": "cost_estimate",
                       "text": "Dhaka Medical College Hospital\nCOST ESTIMATE\nPatient Name: Rafiqul Islam\nSurgery: Tk 2,00,000\nMedicine: Tk 50,000\nTotal: Tk 2,50,000"}]}
st, a = req("/v1/analyze/external-post", camp)
check("analyze", st == 200 and a["claim_fields"]["amount_bdt"] == 250000, json.dumps(a["claim_fields"], ensure_ascii=False))
check("patient name (Bangla)", "রফিকুল" in (a["claim_fields"].get("patient_name") or ""))

st, d = req("/v1/documents/extract", {"doc_id": "x", "text": camp["documents"][0]["text"]})
check("extract", st == 200 and d["fields"]["hospital"] is not None, str(d["fields"]))

img = base64.b64encode(open(os.path.join(HERE, "dhp_test_201_Dancel.png"), "rb").read()).decode()
st, w = req("/v1/documents/handwriting", {"doc_id": "w", "image_b64": img, "mode": "word"})
top = [m["name"] for m in w.get("medicine_candidates", [])]
check("handwriting word", st == 200 and isinstance(w.get("text"), str), f"read={w.get('text')!r} top5={top}")
check("handwriting medicine top-5 has true label 'Dancel'", "Dancel" in top)

print(f"\n{len(fails)} failed: {fails}" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
