"""What the website's backend relies on (integration/ML_INTEGRATION_GUIDE.md)."""
import base64

from fastapi.testclient import TestClient

from aastha_ml.api.app import app
from aastha_ml.document_ai.extract import extract_name

client = TestClient(app)
PDF = base64.b64encode(b"%PDF-1.4\n").decode()
HOSPITAL = "Dhaka Medical College Hospital"


def campaign(cid, **kw):
    doc = {"doc_id": "d1", "doc_type": "cost_estimate",
           "text": f"{HOSPITAL}\nCOST ESTIMATE\nPatient Name: Rafiqul Islam\nDiagnosis: Chronic Kidney Disease\nTotal: Tk 2,50,000"}
    return {"campaign_id": cid, "text": "আমার বাবা খুব অসুস্থ। সাহায্য প্রয়োজন।", "patient_name": "Rafiqul Islam", "hospital": HOSPITAL,
            "amount_bdt": 250000, "documents": [doc]} | kw


def test_form_fields_replace_what_is_read_from_the_text():
    f = client.post("/v1/analyze/external-post", json=campaign("c1", hospital="DMCH")).json()["claim_fields"]
    assert (f["patient_name"], f["hospital"], f["amount_bdt"]) == ("Rafiqul Islam", HOSPITAL, 250000)


def test_honest_campaign_is_low_and_false_claim_is_high():
    assert client.post("/v1/analyze/external-post", json=campaign("c2")).json()["risk_level"] == "low_concern"
    bad = client.post("/v1/analyze/external-post", json=campaign("c3", patient_name="Salma Khatun", hospital="Square Hospital", amount_bdt=900000)).json()
    assert bad["risk_level"] == "high_concern"
    assert {"HOSPITAL_MISMATCH", "PATIENT_NAME_MISMATCH", "AMOUNT_EXCEEDS_EVIDENCE"} <= {s["code"] for s in bad["signals"]}


def test_ill_is_not_a_name():
    assert extract_name("আমার বাবা খুব অসুস্থ, সাহায্য প্রয়োজন।") is None
    assert extract_name("আমার বাবা রফিকুল ইসলাম এখন হাসপাতালে।") == "রফিকুল ইসলাম"


def test_pdf_is_a_warning_in_a_campaign_and_422_alone():
    r = client.post("/v1/analyze/external-post", json=campaign("c4", documents=[{"doc_id": "p", "doc_type": "invoice", "image_b64": PDF}], images=[PDF]))
    assert r.status_code == 200 and {"DOC_UNREADABLE", "PHOTO_UNREADABLE"} <= {s["code"] for s in r.json()["signals"]}
    for path in ("/v1/documents/extract", "/v1/documents/handwriting"):
        r = client.post(path, json={"doc_id": "p", "image_b64": PDF})
        assert r.status_code == 422 and "PDF" in r.json()["detail"]


def test_v2_triage_refuses_a_campaign_instead_of_approving_it():
    assert client.post("/v2/triage/monce-tri", json=campaign("c5")).status_code == 422
