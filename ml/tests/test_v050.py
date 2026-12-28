"""Release 0.5.0: several instances on one database, audit log, metrics, stricter fixed rules."""
import base64
import io
import json
import re
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from test_v040 import BILL, HOSPITAL, campaign, codes, drawing, guarded, pdf, url  # noqa: F401 - url is a fixture

from aastha_ml.api import app as service
from aastha_ml.api.observe import metrics
from aastha_ml.case_linking.store import CaseStore, _dump
from aastha_ml.document_ai import pages
from aastha_ml.pipeline import Analyzer
from aastha_ml.vision.reuse import UnreadableImage

LONG = ("আমার বাবা তিন মাস ধরে হাসপাতালে ভর্তি আছেন এবং প্রতি সপ্তাহে তিনবার ডায়ালাইসিস করাতে হচ্ছে। আমাদের পরিবারের পক্ষে এত টাকা "
        "জোগাড় করা আর সম্ভব নয়। জমি বিক্রি করেছি, আত্মীয়দের কাছ থেকে ধার নিয়েছি। দয়া করে যে যতটুকু পারেন সাহায্য করুন। "
        "Every small amount helps us to continue the treatment. Thank you very much for reading this appeal and sharing it.")


# ---------- several instances ----------
def test_two_instances_know_the_same(url):  # noqa: F811
    a, b = Analyzer(store=CaseStore(url)), Analyzer(store=CaseStore(url))
    a.analyze(campaign("old"))
    r = b.analyze(campaign("new", pay="01911000003", source="facebook"))
    assert "PAYMENT_REDIRECT" in codes(r)
    a.erase("old")
    assert b.graph("old", 2) is None and "old" not in b.registry.graph
    assert "COPIED_APPEAL" not in codes(b.analyze(campaign("third", pay="01811000009"), register=False)) or \
        "old" not in str(b.analyze(campaign("third", pay="01811000009"), register=False).case_matches)


def test_instances_at_the_same_time_miss_nothing(url):  # noqa: F811
    """Every campaign shares the payment number of one other. Whoever comes second must find the first, on any instance."""
    nodes, found, errors = [Analyzer(store=CaseStore(url)) for _ in range(3)], [], []

    def send(node, who):
        try:
            for i in range(6):
                r = node.analyze(campaign(f"{who}-{i}", f"{who} Hossain", f"0171100{i:04d}"))
                found.extend(m.campaign_id for m in r.case_matches if m.campaign_id.endswith(f"-{i}"))
        except Exception as e:  # noqa: BLE001 - reported by the assert below
            errors.append(e)

    threads = [threading.Thread(target=send, args=x) for x in zip(nodes, ("Karim", "Salma", "Dipok"))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    assert len(found) == 6 * 3  # three campaigns on each number: the second finds 1, the third 2
    for n in nodes:
        assert n.graph("Karim-0", 1) and len(n.registry.cases) == 18


def test_database_of_version_040_is_taken_over(tmp_path):
    file = tmp_path / "old.db"
    a = Analyzer()
    rec, _, _ = a.build_record(campaign("old"))
    with sqlite3.connect(file) as c:
        c.execute("CREATE TABLE aastha_ml_cases (campaign_id TEXT PRIMARY KEY, record TEXT NOT NULL)")
        c.execute("INSERT INTO aastha_ml_cases VALUES (?, ?)", ("old", _dump(rec, [])))
    b = Analyzer(store=CaseStore(f"sqlite:///{file}"))
    assert "PAYMENT_REDIRECT" in codes(b.analyze(campaign("new", pay="01911000003", source="facebook")))


# ---------- audit, metrics, log ----------
def test_audit_log(url, monkeypatch):  # noqa: F811
    a = Analyzer(store=CaseStore(url))
    monkeypatch.setattr(service, "analyzer", a)
    c = TestClient(service.app)
    body = campaign("x").model_dump(mode="json")
    c.post("/v1/analyze/campaign", json=body)
    c.post("/v1/analyze/external-post", json=body | {"campaign_id": "post"})
    c.delete("/v1/cases/x")
    log = c.get("/v1/audit", params={"campaign_id": "x"}).json()
    assert [r["action"] for r in log] == ["erase", "analyze"] and log[1]["result"].startswith("low_concern")
    assert len(c.get("/v1/audit").json()) == 2
    with a.store.exclusive():
        assert a.store._run("SELECT record FROM aastha_ml_cases") == [("",)]  # nothing about the person is left


def test_log_and_metrics_have_no_personal_data(capsys):
    c = guarded(keys=("a-secret-key",))
    r = c.post("/size", headers={"Authorization": "Bearer a-secret-key", "X-Request-ID": "abc-1"}, content=b"Rafiqul")
    assert r.status_code == 200 and r.headers["x-request-id"] == "abc-1"
    assert len(c.post("/size", headers={"X-Request-ID": "bad id\t"}).headers["x-request-id"]) == 32
    TestClient(service.app).get("/v1/cases/a-campaign-id/graph")
    text = metrics()[0].decode()
    assert re.search(r'aastha_requests_total\{path="/v1/cases/\{campaign_id\}/graph",status="404"\} ', text)
    assert "a-campaign-id" not in text and "a-secret-key" not in text


def test_the_log_line(caplog):
    from aastha_ml.api import observe
    observe.log.addHandler(caplog.handler)
    try:
        guarded(keys=("a-secret-key",)).post("/size", headers={"X-API-Key": "a-secret-key"})
    finally:
        observe.log.removeHandler(caplog.handler)
    line = json.loads(caplog.records[-1].getMessage())
    assert (line["path"], line["status"], line["method"]) == ("/size", 200, "POST")
    assert re.fullmatch("key-[0-9a-f]{8}", line["caller"])


# ---------- nothing to check ----------
@pytest.mark.parametrize("docs, code", [
    ([], "NO_EVIDENCE"),
    ([{"doc_id": "d", "doc_type": "cost_estimate", "text": "visiting hours 4 to 6"}], "NOTHING_FOUND_IN_DOCS"),
    ([{"doc_id": "d", "doc_type": "cost_estimate", "image_b64": "JVBERi0="}], "DOC_UNREADABLE")])
def test_a_claim_that_was_not_checked_goes_to_a_person(docs, code):
    r = Analyzer().analyze(campaign("x", documents=docs))
    assert r.risk_level.value == "review_required" and code in codes(r)


# ---------- disguised copies ----------
def test_copies_with_small_changes_or_without_a_number():
    a = Analyzer()
    a.analyze(campaign("old", text=LONG))
    changed = LONG.replace("তিন মাস", "চার মাস").replace("Thank you", "Thanks")
    for text, pay in ((changed, "01911000003"), (LONG, ""), (changed, "")):
        r = a.analyze(campaign("new", "Kamal Hossain", pay, text=text, hospital="Square Hospital"), register=False)
        assert "COPIED_APPEAL" in codes(r) and r.risk_level.value != "low_concern"
    # the same patient again without a number is no warning: nobody can say that the number was changed
    assert "COPIED_APPEAL" not in codes(a.analyze(campaign("again", pay="", text=LONG), register=False))
    other = LONG[:150] + " Our house burned down last night, we lost everything and need clothes, food and a roof for five people."
    assert "COPIED_APPEAL" not in codes(a.analyze(campaign("new", pay="01911000003", text=other), register=False))


# ---------- files ----------
def test_rare_picture_formats_are_refused():
    for kind in ("TIFF", "GIF", "BMP", "PPM"):
        buf = io.BytesIO()
        drawing("bill").save(buf, format=kind)
        with pytest.raises(UnreadableImage):
            pages.read_file(base64.b64encode(buf.getvalue()).decode())


# ---------- files saved by a program for editing pictures ----------
def test_files_from_an_editing_program():
    buf, exif = io.BytesIO(), Image.Exif()
    exif[305] = "Adobe Photoshop 25.0 (Windows)"
    drawing("bill").save(buf, format="JPEG", exif=exif)
    photo = base64.b64encode(buf.getvalue()).decode()
    buf = io.BytesIO()
    drawing("bill").save(buf, format="PDF", creator="Canva")
    for file, name in ((photo, "Photoshop"), (base64.b64encode(buf.getvalue()).decode(), "Canva")):
        assert pages.read_file(file, BILL).editor == name
        r = Analyzer().analyze(campaign("x", documents=[
            {"doc_id": "d", "doc_type": "cost_estimate", "text": BILL, "image_b64": file}]))
        assert "DOC_EDITED" in codes(r) and r.risk_level.value == "review_required"
    assert pages.read_file(pdf(drawing("bill")), BILL).editor is None and HOSPITAL in BILL
