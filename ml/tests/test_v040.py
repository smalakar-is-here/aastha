"""Release 0.4.0: saved campaigns, API key and limits, PDF files."""
import base64
import io
import os
import threading
from contextlib import contextmanager

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from aastha_ml.api import app as service
from aastha_ml.api.guard import Guard, RateLimit, Settings, load_settings
from aastha_ml.case_linking.store import CaseStore, StorageError, open_store
from aastha_ml.common.schemas import CampaignIn
from aastha_ml.document_ai import pages
from aastha_ml.models_dir import model_path
from aastha_ml.pipeline import Analyzer
from aastha_ml.vision.reuse import UnreadableImage

HOSPITAL = "Dhaka Medical College Hospital"
BILL = f"{HOSPITAL}\nPatient Name: Rafiqul Islam\nDiagnosis: Chronic Kidney Disease\nTotal: Tk 2,50,000"
POSTGRES = os.environ.get("AASTHA_TEST_POSTGRES_URL")


def campaign(cid, name="Rafiqul Islam", pay="01711000001", **kw):
    doc = {"doc_id": "d", "doc_type": "cost_estimate", "text": BILL.replace("Rafiqul Islam", name)}
    return CampaignIn(**{"campaign_id": cid, "text": f"সাহায্য প্রয়োজন। বিকাশ {pay}", "patient_name": name,
                         "hospital": HOSPITAL, "amount_bdt": 250000, "payment_number": pay,
                         "diagnosis": "Chronic Kidney Disease",
                         "documents": [doc]} | kw)


def drawing(*lines):
    img = Image.new("RGB", (620, 877), "white")
    for i, text in enumerate(lines):
        ImageDraw.Draw(img).text((40, 40 + 60 * i), text, fill="black")
    return img


def pdf(*images):
    buf = io.BytesIO()
    images[0].save(buf, format="PDF", save_all=True, append_images=images[1:])
    return base64.b64encode(buf.getvalue()).decode()


# ---------- saved campaigns ----------
@contextmanager
def database(kind, tmp_path):
    """The address of an empty database."""
    if kind == "sqlite":
        yield f"sqlite:///{tmp_path / 'cases.db'}"
        return
    if not POSTGRES:
        pytest.skip("AASTHA_TEST_POSTGRES_URL is not set")
    import psycopg

    def clean():
        with psycopg.connect(POSTGRES, autocommit=True) as c:
            c.execute("DROP TABLE IF EXISTS aastha_ml_cases, aastha_ml_meta, aastha_ml_audit, aastha_ml_desk_jobs, aastha_ml_desk_results, "
                      "aastha_ml_desk_events, aastha_ml_desk_decisions")

    clean()
    yield POSTGRES
    clean()


@pytest.fixture(params=["sqlite", "postgresql"])
def url(request, tmp_path):
    with database(request.param, tmp_path) as address:
        yield address


def test_after_a_restart_the_answers_are_the_same(url):
    first = Analyzer(store=CaseStore(url))
    first.analyze(campaign("old"))
    first.analyze(campaign("other", "Nasrin Akter"))
    second = Analyzer(store=CaseStore(url))
    assert set(second.registry.cases) == {"old", "other"}
    new = campaign("new", pay="01911000003", source="facebook")
    a, b = (x.analyze(new, register=False) for x in (first, second))
    assert "PAYMENT_REDIRECT" in {s.code for s in b.signals}
    assert a.model_dump() == b.model_dump()
    assert sorted(map(str, first.registry.graph.edges(data=True))) == \
        sorted(map(str, second.registry.graph.edges(data=True)))


# ---------- same words, another payment number ----------
def copy_of(old, **kw):
    a = Analyzer()
    a.analyze(old)
    return a.analyze(campaign("new", pay="01911000003", **{"text": old.text, "diagnosis": None} | kw))


def codes(r):
    return {s.code for s in r.signals}


def test_a_copied_appeal_always_goes_to_a_person():
    old = campaign("old", diagnosis=None)
    r = copy_of(old)  # the link model alone is only 79% sure and says low_concern
    assert r.risk_level.value == "review_required" and r.risk_score < 0.1
    assert "COPIED_APPEAL" in codes(r)
    assert [(m.campaign_id, m.relation) for m in r.case_matches] == [("old", "similar_text")]
    # other name, hospital, number in the text and punctuation: no field of the two campaigns is the same
    other = copy_of(old, name="Kamal Hossain", hospital="Square Hospital",
                    text="সাহায্য প্রয়োজন!! বিকাশ: 01911-000003")
    assert "COPIED_APPEAL" in codes(other) and other.risk_level.value != "low_concern"


def test_a_copy_that_the_model_reports_keeps_its_level_and_link():
    r = copy_of(campaign("old"), diagnosis="Chronic Kidney Disease", source="facebook")
    assert r.risk_level.value == "high_concern"
    assert [m.relation for m in r.case_matches] == ["payment_redirect"]


def test_what_is_not_a_copied_appeal():
    old = campaign("old", diagnosis=None)
    a = Analyzer()
    a.analyze(old)
    same_number = a.analyze(campaign("b", diagnosis=None), register=False)
    sent_again = a.analyze(campaign("old", pay="01911000003", diagnosis=None), register=False)
    no_number = a.analyze(campaign("c", pay="", text=old.text.replace("01711000001", ""), diagnosis=None),
                          register=False)
    other_words = a.analyze(campaign("d", pay="01911000003", text="সাহায্য দরকার", diagnosis=None),
                            register=False)
    for r in (same_number, sent_again, no_number, other_words):
        assert "COPIED_APPEAL" not in codes(r)


def test_many_copies_give_one_signal():
    a = Analyzer()
    for i in range(4):
        r = a.analyze(campaign(f"c{i}", pay=f"0171100000{i}", diagnosis=None))
    assert [s.evidence["campaign_ids"] for s in r.signals if s.code == "COPIED_APPEAL"] == [["c0", "c1", "c2"]]


def test_the_database_has_no_payment_number(url):
    store = CaseStore(url)
    Analyzer(store=store).analyze(campaign("old"))
    with store.exclusive():
        text = store._run("SELECT record FROM aastha_ml_cases")[0][0]
    assert "pay_" in text and "01711000001" not in text


def test_erased_and_corrected_campaigns_leave_nothing_behind(url):
    a = Analyzer(store=CaseStore(url))
    a.analyze(campaign("x"))
    a.analyze(campaign("y", "Nasrin Akter", "01711000001"))
    a.analyze(campaign("x", "Kamal Hossain", "01811000009"))  # sent again with other data
    assert a.registry.cases["x"].fields.patient_name == "Kamal Hossain"
    z = a.analyze(campaign("z", "Salma Khatun", "01711000001", text="আমার বোনের জন্য দোয়া চাই"), register=False)
    assert [m.campaign_id for m in z.case_matches] == ["y"]
    assert a.erase("x") and not a.erase("x")
    a.erase("y")
    for now in (a, Analyzer(store=CaseStore(url))):
        assert not now.registry.cases and not now.registry.graph and not now.registry._hash_ids
        assert not now.registry._by_name and not now.registry._by_pay and not now.registry._by_text


def test_an_erased_campaign_does_not_come_back_through_a_link(url):
    a = Analyzer(store=CaseStore(url))
    a.analyze(campaign("x"))
    assert a.analyze(campaign("y", "Nasrin Akter")).case_matches
    a.erase("x")
    assert "x" not in Analyzer(store=CaseStore(url)).registry.graph


def test_another_hmac_key_is_refused(url, monkeypatch):
    monkeypatch.setenv("AASTHA_HMAC_KEY", "first")
    CaseStore(url)
    monkeypatch.setenv("AASTHA_HMAC_KEY", "second")
    with pytest.raises(StorageError, match="AASTHA_HMAC_KEY"):
        CaseStore(url)


def test_campaigns_sent_at_the_same_time_are_all_saved(url):
    a, errors = Analyzer(store=CaseStore(url)), []

    def send(k):
        try:
            for i in range(5):
                a.analyze(campaign(f"{k}-{i}", pay=f"0171100{k}{i:03d}"))
        except Exception as e:  # noqa: BLE001 - reported by the assert below
            errors.append(e)

    threads = [threading.Thread(target=send, args=(k,)) for k in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(Analyzer(store=CaseStore(url)).registry.cases) == len(a.registry.cases) == 30


def test_a_lost_connection_is_opened_again(url):
    store = CaseStore(url)
    store._conn.close()
    Analyzer(store=store).analyze(campaign("x"))
    assert len(Analyzer(store=store).registry.cases) == 1 and store.ok()


def test_a_failed_save_is_an_error_and_not_half_done(tmp_path, monkeypatch):
    a = Analyzer(store=CaseStore(f"sqlite:///{tmp_path / 'c.db'}"))
    monkeypatch.setattr(service, "analyzer", a)
    client = TestClient(service.app)

    def broken(*_):
        raise StorageError("the database cannot be used")

    monkeypatch.setattr(a.store, "save", broken)
    r = client.post("/v1/analyze/campaign", json=campaign("x").model_dump(mode="json"))
    assert r.status_code == 503 and "nothing was saved" in r.json()["detail"] and not a.registry.cases


def test_erase_endpoint_and_health(tmp_path, monkeypatch):
    a = Analyzer(store=CaseStore(f"sqlite:///{tmp_path / 'c.db'}"))
    monkeypatch.setattr(service, "analyzer", a)
    client = TestClient(service.app)
    assert client.get("/health").json()["storage"] == "sqlite"
    client.post("/v1/analyze/campaign", json=campaign("x").model_dump(mode="json"))
    assert client.delete("/v1/cases/x").status_code == 204
    assert client.delete("/v1/cases/x").status_code == 404
    monkeypatch.setattr(a.store, "ok", lambda: False)
    assert client.get("/health").json()["status"] == "database_unavailable"


def test_storage_addresses():
    assert open_store("") is None and open_store(None) is None
    with pytest.raises(StorageError, match="jdbc"):
        open_store("jdbc:postgresql://db/aastha")
    with pytest.raises(StorageError) as e:
        CaseStore("postgresql://someone:secret@localhost:1/aastha", wait_seconds=0)
    assert "secret" not in str(e.value)


# ---------- API key and limits ----------
def guarded(**kw):
    app = FastAPI()

    @app.post("/size")
    async def size(r: Request) -> int:
        return len(await r.body())

    @app.get("/health")
    def health() -> str:
        return "ok"

    app.add_middleware(Guard, settings=Settings(**kw))
    return TestClient(app)


def test_api_key():
    c = guarded(keys=("old-key", "new-key"))
    assert c.get("/health").status_code == 200
    assert c.post("/size").status_code == 401
    assert c.post("/size", headers={"X-API-Key": "wrong"}).status_code == 401
    for key in ("old-key", "new-key"):
        r = c.post("/size", headers={"X-API-Key": key}, content=b"12345")
        assert (r.status_code, r.json()) == (200, 5)


def test_too_large_requests():
    c = guarded(max_body=1000)
    assert c.post("/size", content=b"x" * 1000).json() == 1000
    assert c.post("/size", content=b"x" * 1001).status_code == 413
    assert c.post("/size", content=(b"x" * 300 for _ in range(3))).json() == 900  # without a length
    assert c.post("/size", content=(b"x" * 300 for _ in range(4))).status_code == 413


def test_too_many_requests():
    c = guarded(keys=("k",), per_minute=3)
    assert [c.post("/size").status_code for _ in range(4)] == [401, 401, 401, 429]
    ok = [c.post("/size", headers={"X-API-Key": "k"}) for _ in range(4)]
    assert [r.status_code for r in ok] == [200, 200, 200, 429]
    assert int(ok[-1].headers["retry-after"]) >= 1
    now = [0.0]
    limit = RateLimit(60, clock=lambda: now[0])
    assert [limit.wait("a") > 0 for _ in range(61)] == [False] * 60 + [True]
    now[0] = 1.0
    assert limit.wait("a") == 0 and limit.wait("a") > 0


def test_production_needs_secrets():
    good = {"AASTHA_ENV": "production", "AASTHA_API_KEYS": "k" * 24, "AASTHA_HMAC_KEY": "h" * 24}
    assert load_settings(good).keys == ("k" * 24,)
    for bad in ({"AASTHA_API_KEYS": ""}, {"AASTHA_API_KEYS": "short"}, {"AASTHA_HMAC_KEY": ""}):
        with pytest.raises(RuntimeError, match="production"):
            load_settings(good | bad)


def test_limits_of_a_campaign():
    c, body = TestClient(service.app), campaign("x").model_dump(mode="json")
    for bad in ({"text": "x" * 20_001}, {"documents": body["documents"] * 21}, {"images": ["x"] * 21}):
        assert c.post("/v1/analyze/external-post", json=body | bad).status_code == 422


# ---------- PDF ----------
@pytest.fixture
def ocr(monkeypatch):
    """OCR that finds the given texts, one for each page."""
    def use(*texts):
        left = list(texts)
        monkeypatch.setattr("aastha_ml.document_ai.ocr.ocr_image", lambda img: (left.pop(0), 0.9))
    return use


def test_all_pages_of_a_pdf_are_read(ocr):
    ocr("Hospital information", BILL)
    r = TestClient(service.app).post("/v1/documents/extract", json={
        "doc_id": "p", "image_b64": pdf(drawing("info"), drawing("bill"))}).json()
    assert (r["pages"], r["pages_read"], r["ocr_confidence"]) == (2, 2, 0.9)
    assert r["fields"]["amount_bdt"] == 250000 and r["fields"]["patient_name"] == "Rafiqul Islam"


def test_only_pages_about_a_patient_get_a_fingerprint(ocr):
    ocr(BILL, "Visiting hours 4 to 6", "", BILL)
    f = pages.read_file(pdf(
        drawing(*["Hospital bill of the patient"] * 5), drawing(*["Visiting hours"] * 5), drawing(),
        drawing(*["Second bill, another department"] * 8)))
    assert f.pages_read == 4 and len(f.hashes) == 2


def test_a_long_pdf_is_reported_as_partly_read(ocr):
    ocr(*[BILL] * pages.MAX_PAGES)
    file = pdf(*[drawing(f"page {i}") for i in range(pages.MAX_PAGES + 2)])
    a = Analyzer().analyze(campaign("x", documents=[
        {"doc_id": "p", "doc_type": "cost_estimate", "image_b64": file}]))
    assert "DOC_PARTLY_READ" in {s.code for s in a.signals}
    assert (a.documents[0].pages, a.documents[0].pages_read) == (pages.MAX_PAGES + 2, pages.MAX_PAGES)
    assert a.risk_level.value == "low_concern"


def test_the_same_pdf_for_another_patient_is_found():
    file = pdf(drawing("Rafiqul Islam", "bill"))
    doc = {"doc_id": "p", "doc_type": "cost_estimate", "image_b64": file}
    a = Analyzer()
    a.analyze(campaign("x", documents=[doc | {"text": BILL}]))
    b = a.analyze(campaign("y", "Nasrin Akter", "01811000002",
                           documents=[doc | {"text": BILL.replace("Rafiqul Islam", "Nasrin Akter")}]))
    assert "document_reuse" in {m.relation for m in b.case_matches}


def test_damaged_files_and_huge_pictures():
    for raw in (b"%PDF-1.4\n", b"not a file", b""):
        with pytest.raises(UnreadableImage):
            pages.read_file(base64.b64encode(raw).decode())
    buf = io.BytesIO()
    Image.new("1", (9000, 9000)).save(buf, format="PNG")
    with pytest.raises(UnreadableImage, match="million"):
        pages.read_file(base64.b64encode(buf.getvalue()).decode())


def test_pdfs_from_several_threads():
    file, out = pdf(drawing("a"), drawing("b")), []
    threads = [threading.Thread(target=lambda: out.append(pages.read_file(file, "text").pages))
               for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert out == [2] * 8


# ---------- models ----------
def test_a_clone_without_git_lfs_runs_without_the_models(tmp_path, monkeypatch):
    monkeypatch.setenv("AASTHA_MODELS_DIR", str(tmp_path))
    (tmp_path / "ner").mkdir()
    (tmp_path / "ner/config.json").write_text("{}")
    assert model_path("ner")
    (tmp_path / "ner/model.pt").write_text("version https://git-lfs.github.com/spec/v1\noid sha256:0\n")
    assert model_path("ner") is None
