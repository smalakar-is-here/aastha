"""Release 0.6.0: background jobs, decisions of the verifiers, quality report and alarms."""
import threading
import time
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient
from test_v040 import campaign, codes, database, url  # noqa: F401 - url is a fixture

from aastha_ml import quality
from aastha_ml.api import app as service
from aastha_ml.api import worker as worker_module
from aastha_ml.api.worker import Workers
from aastha_ml.case_linking import desk as desk_module
from aastha_ml.case_linking.desk import MAX_ATTEMPTS
from aastha_ml.case_linking.store import CaseStore
from aastha_ml.pipeline import Analyzer


@pytest.fixture(params=["memory", "sqlite", "postgresql"])
def analyzer(request, monkeypatch, tmp_path):
    with nullcontext() if request.param == "memory" else database(request.param, tmp_path) as address:
        a = Analyzer(store=CaseStore(address) if address else None)
        monkeypatch.setattr(service, "analyzer", a)
        yield a


def body(cid, **kw):
    return campaign(cid, **kw).model_dump(mode="json")


def job(analyzer, job_id):
    with analyzer.desk.exclusive():
        return (analyzer.desk.jobs([job_id]) or [None])[0]


def submit(analyzer, c):
    with analyzer.desk.exclusive():
        return analyzer.desk.submit(c.campaign_id, c.model_dump_json(), "test")["job_id"]


def run(analyzer, sql, *args):
    with analyzer.desk.exclusive():
        return analyzer.desk._run(sql, args)


# ---------- jobs ----------
def test_a_job_gives_the_same_answer_as_a_direct_request(analyzer):
    direct = Analyzer().analyze(campaign("a")).model_dump(mode="json")
    with TestClient(service.app) as c:  # "with" starts the workers
        r = c.post("/v1/jobs", json=body("a"))
        assert r.status_code == 202 and r.json()["result"] is None
        for _ in range(100):
            got = c.get("/v1/jobs", params={"id": [r.json()["job_id"], "unknown"]}).json()
            if got[0]["state"] == "done":
                break
            time.sleep(0.1)
    assert len(got) == 1 and got[0]["result"] == direct and got[0]["attempts"] == 1
    assert "a" in analyzer.registry.cases


def test_nothing_readable_is_left_in_the_queue(analyzer):
    job_id = submit(analyzer, campaign("a"))
    text = str(run(analyzer, "SELECT * FROM aastha_ml_desk_jobs"))
    assert "Rafiqul" not in text and "01711000001" not in text
    assert Workers(analyzer, 0).step()
    row = run(analyzer, "SELECT campaign, answer FROM aastha_ml_desk_jobs WHERE job_id = ?", job_id)[0]
    assert row[0] == "" and row[1] and "Rafiqul" not in row[1]
    assert job(analyzer, job_id)["result"]["campaign_id"] == "a"


def test_a_newer_version_replaces_the_waiting_one(analyzer):
    old, new = submit(analyzer, campaign("a")), submit(analyzer, campaign("a", amount_bdt=900000))
    w = Workers(analyzer, 0)
    assert w.step() and not w.step()
    assert job(analyzer, old)["state"] == "replaced" and job(analyzer, new)["state"] == "done"


def test_two_versions_are_never_analyzed_at_the_same_time(analyzer):
    submit(analyzer, campaign("a"))
    with analyzer.desk.exclusive():
        first = analyzer.desk.claim("one")
    submit(analyzer, campaign("a"))
    other = submit(analyzer, campaign("b"))
    with analyzer.desk.exclusive():
        assert first and analyzer.desk.claim("two")[0] == other and analyzer.desk.claim("two") is None


def test_every_job_is_done_exactly_once(url):  # noqa: F811
    nodes = [Analyzer(store=CaseStore(url)) for _ in range(3)]
    ids = [submit(nodes[0], campaign(f"c{i}", f"Person {chr(65 + i)}", f"0171100{i:04d}")) for i in range(12)]
    workers = [Workers(n, 2, idle_seconds=0.05) for n in nodes]
    [w.start() for w in workers]
    end = time.monotonic() + 60
    while any(job(nodes[0], i)["state"] != "done" for i in ids) and time.monotonic() < end:
        time.sleep(0.1)
    [w.stop() for w in workers]
    assert [job(nodes[0], i)["attempts"] for i in ids] == [1] * 12
    assert run(nodes[0], "SELECT COUNT(*) FROM aastha_ml_desk_events") == [(12,)]


def test_a_lost_worker_is_replaced_and_its_result_refused(analyzer, monkeypatch):
    job_id = submit(analyzer, campaign("a"))
    with analyzer.desk.exclusive():
        analyzer.desk.claim("dead")
    w = Workers(analyzer, 0)
    assert not w.step()  # it could still be working
    monkeypatch.setattr(desk_module, "LEASE_SECONDS", -1)
    assert w.step() and job(analyzer, job_id)["attempts"] == 2
    with pytest.raises(desk_module.JobGone):
        analyzer.analyze(campaign("a", amount_bdt=1), job=(job_id, "dead"))
    assert analyzer.registry.cases["a"].fields.amount_bdt == 250000


def test_a_living_worker_keeps_its_job(analyzer):
    job_id = submit(analyzer, campaign("a"))
    with analyzer.desk.exclusive():
        analyzer.desk.claim("alive")
    run(analyzer, "UPDATE aastha_ml_desk_jobs SET changed = ?", desk_module.now(hours=1))
    with analyzer.desk.exclusive():
        analyzer.desk.alive("alive", [job_id])
        assert analyzer.desk.claim("other") is None


def test_a_stopped_service_gives_its_jobs_back(analyzer):
    job_id, w = submit(analyzer, campaign("a")), Workers(analyzer, 0)
    with analyzer.desk.exclusive():
        analyzer.desk.claim(w.name)
    w.stop()
    assert job(analyzer, job_id)["state"] == "queued" and job(analyzer, job_id)["attempts"] == 0
    assert not w.step()  # a stopped one takes no new job
    assert Workers(analyzer, 0).step() and job(analyzer, job_id)["state"] == "done"


def test_a_campaign_that_breaks_the_analysis_does_not_block_the_others(analyzer, monkeypatch):
    real = analyzer.analyze

    def analyze(c, **kw):
        if c.campaign_id == "bad":
            raise ValueError("Rafiqul Islam 01711000001")
        return real(c, **kw)

    monkeypatch.setattr(analyzer, "analyze", analyze)
    bad, good, w = submit(analyzer, campaign("bad")), submit(analyzer, campaign("good")), Workers(analyzer, 0)
    assert sum(w.step() for _ in range(MAX_ATTEMPTS + 2)) == MAX_ATTEMPTS + 1
    b = job(analyzer, bad)
    assert (b["state"], b["attempts"], b["error"]) == ("failed", MAX_ATTEMPTS, "internal error (ValueError)")
    assert job(analyzer, good)["state"] == "done"


def test_worker_survives_a_database_that_was_away(analyzer, monkeypatch):
    real, calls = worker_module.Workers.step, []

    def step(self):
        calls.append(1)
        if len(calls) == 1:
            raise worker_module.StorageError("away")
        return real(self)

    monkeypatch.setattr(worker_module.Workers, "step", step)
    job_id, w = submit(analyzer, campaign("a")), Workers(analyzer, 1, idle_seconds=0.05)
    w.start()
    end = time.monotonic() + 30
    while job(analyzer, job_id)["state"] != "done" and time.monotonic() < end:
        time.sleep(0.05)
    w.stop()
    assert job(analyzer, job_id)["state"] == "done"


def test_a_full_queue_is_refused(analyzer, monkeypatch):
    c = TestClient(service.app)
    monkeypatch.setattr(service, "MAX_JOBS", 1)
    assert c.post("/v1/jobs", json=body("a")).status_code == 202
    r = c.post("/v1/jobs", json=body("b"))
    assert r.status_code == 503 and r.headers["retry-after"] == "60"
    monkeypatch.setattr(service, "MAX_JOBS", 10)
    monkeypatch.setattr(service, "MAX_JOBS_MB", 0.0001)
    assert c.post("/v1/jobs", json=body("b")).status_code == 503


def test_erasing_also_stops_a_waiting_or_running_job(analyzer):
    c = TestClient(service.app)
    waiting = submit(analyzer, campaign("a"))
    assert c.delete("/v1/cases/a").status_code == 204 and job(analyzer, waiting) is None
    running = submit(analyzer, campaign("b"))
    with analyzer.desk.exclusive():
        analyzer.desk.claim("w")
    c.delete("/v1/cases/b")
    with pytest.raises(desk_module.JobGone):
        analyzer.analyze(campaign("b"), job=(running, "w"))
    assert "b" not in analyzer.registry.cases and Analyzer.graph(analyzer, "b", 1) is None
    assert run(analyzer, "SELECT COUNT(*) FROM aastha_ml_desk_results") == [(0,)]


def test_old_answers_are_deleted(analyzer, monkeypatch):
    job_id, w = submit(analyzer, campaign("a")), Workers(analyzer, 0)
    w.step()
    monkeypatch.setenv("AASTHA_JOB_KEEP_DAYS", "0")
    w.step()
    assert job(analyzer, job_id) is None and "a" in analyzer.registry.cases


def test_memory_survives_an_error():
    a = Analyzer()
    a.analyze(campaign("a"))
    with pytest.raises(ValueError), a.desk.exclusive():
        a.desk.submit("b", "{}", "")
        raise ValueError
    assert run(a, "SELECT COUNT(*) FROM aastha_ml_desk_jobs") == [(0,)]
    assert run(a, "SELECT campaign_id FROM aastha_ml_desk_results") == [("a",)]


# ---------- decisions ----------
def test_decision(analyzer):
    c = TestClient(service.app)
    assert c.post("/v1/cases/a/decision", json={"outcome": "genuine"}).status_code == 404
    c.post("/v1/analyze/campaign", json=body("a", documents=[]))
    assert c.post("/v1/cases/a/decision", json={"outcome": "fraud"}).status_code == 422
    assert c.post("/v1/cases/a/decision", json={"outcome": "genuine", "note": "Rafiqul"}).status_code == 422
    assert c.post("/v1/cases/a/decision", json={"outcome": "faulty"}).status_code == 204
    assert c.post("/v1/cases/a/decision", json={"outcome": "genuine", "wrong_signals": ["NO_EVIDENCE"]}).status_code == 204
    rows = c.get("/v1/decisions").json()
    assert len(rows) == 1 and rows[0]["outcome"] == "genuine" and len(rows[0]["inputs"]) == 14
    assert rows[0]["risk_level"] == "review_required" and rows[0]["script"] == "bangla" and rows[0]["codes"] == ["NO_EVIDENCE"]
    assert "campaign_id" not in rows[0] and "Rafiqul" not in str(rows)
    q = c.get("/v1/quality").json()
    assert q["outcomes"] == {"genuine": 1, "faulty": 0, "unsure": 0} and not q["enough_decisions"]
    assert q["signals"] == [{"code": "NO_EVIDENCE", "marked_wrong": quality.share(1, 1)}]
    c.delete("/v1/cases/a")
    assert c.get("/v1/decisions").json() == []


def test_the_result_of_the_moment_of_the_decision_is_kept(analyzer):
    c = TestClient(service.app)
    c.post("/v1/analyze/campaign", json=body("a", documents=[]))
    c.post("/v1/cases/a/decision", json={"outcome": "genuine"})
    c.post("/v1/analyze/campaign", json=body("a"))
    assert c.get("/v1/decisions").json()[0]["risk_level"] == "review_required"


def test_shares():
    s = quality.share(8, 10)
    assert (s["share"], s["low"], s["high"]) == (0.8, 0.4902, 0.9433)  # textbook values of the Wilson interval
    assert quality.share(0, 0)["share"] is None and quality.share(0, 5)["low"] == 0 and quality.share(5, 5)["high"] == 1


# ---------- alarms ----------
def fill(a, days, level, n, found=()):
    with a.desk.exclusive():
        for _ in range(n):
            a.desk.remember(None, level, 0.5, "latin", list(found), {}, {})
        a.desk._run("UPDATE aastha_ml_desk_events SET at = ? WHERE at > ?", (desk_module.now(days=days), desk_module.now(minutes=5)))


def alarms(a):
    with a.desk.exclusive():
        return [x["code"] for x in quality.alarms(a.desk)]


def test_alarm_when_the_share_of_high_jumps(analyzer):
    fill(analyzer, 20, "high_concern", 20)
    fill(analyzer, 20, "low_concern", 180)
    fill(analyzer, 2, "high_concern", 4)
    fill(analyzer, 2, "low_concern", 36)
    assert alarms(analyzer) == []  # 10% before and now
    fill(analyzer, 2, "high_concern", 30)
    assert alarms(analyzer) == ["HIGH_SHARE_CHANGED"]
    service._alarms_at = -1e9
    text = TestClient(service.app).get("/metrics").text
    assert 'aastha_alarm{code="HIGH_SHARE_CHANGED"} 1.0' in text and 'aastha_alarm{code="MORE_UNREADABLE"} 0.0' in text


def test_alarm_when_documents_cannot_be_read(analyzer):
    fill(analyzer, 20, "review_required", 150)
    fill(analyzer, 2, "review_required", 20)
    fill(analyzer, 2, "review_required", 20, ["DOC_UNREADABLE"])
    assert alarms(analyzer) == ["MORE_UNREADABLE"]


def test_no_alarm_for_few_campaigns(analyzer):
    fill(analyzer, 20, "low_concern", 99)
    fill(analyzer, 2, "high_concern", 29)
    assert alarms(analyzer) == []


def test_alarms_for_missed_faults_and_jobs(analyzer):
    for i in range(3):
        with analyzer.desk.exclusive():
            analyzer.desk.remember(f"c{i}", "low_concern", 0.1, "latin", [], {}, {})
            analyzer.desk.decide(f"c{i}", "faulty", [], "")
    submit(analyzer, campaign("late"))
    run(analyzer, "UPDATE aastha_ml_desk_jobs SET created = ?", desk_module.now(hours=1))
    assert alarms(analyzer) == ["FAULTS_MISSED", "JOBS_WAITING"]
    run(analyzer, "UPDATE aastha_ml_desk_jobs SET state = 'failed'")
    for i in range(2):
        submit(analyzer, campaign(f"f{i}"))
    run(analyzer, "UPDATE aastha_ml_desk_jobs SET state = 'failed'")
    assert alarms(analyzer) == ["FAULTS_MISSED", "JOBS_FAILED"]


def test_requests_and_workers_at_the_same_time(analyzer):
    """Direct requests, jobs, decisions and questions from many threads: no deadlock, no lost campaign."""
    errors = []

    def use(who):
        c = TestClient(service.app)
        for i in range(5):
            cid = f"{who}-{i}"
            answers = [c.post("/v1/analyze/campaign", json=body(cid)), c.post(f"/v1/cases/{cid}/decision", json={"outcome": "unsure"}),
                       c.post("/v1/jobs", json=body(cid)), c.get("/v1/quality"), c.get("/metrics")]
            errors.extend(a.text for a in answers if a.status_code >= 300)

    w = Workers(analyzer, 2, idle_seconds=0.05)
    w.start()
    threads = [threading.Thread(target=use, args=(n,), daemon=True) for n in "abcd"]
    [t.start() for t in threads]
    [t.join(90) for t in threads]
    end = time.monotonic() + 30
    while run(analyzer, "SELECT COUNT(*) FROM aastha_ml_desk_jobs WHERE state IN ('queued', 'running')") != [(0,)] and time.monotonic() < end:
        time.sleep(0.1)
    w.stop()
    assert not errors and not any(t.is_alive() for t in threads)
    assert len(analyzer.registry.cases) == 20
    assert run(analyzer, "SELECT DISTINCT state FROM aastha_ml_desk_jobs") == [("done",)]
    assert "NO_EVIDENCE" not in codes(analyzer.analyze(campaign("last")))


def test_reasons_are_written_for_people():
    r = Analyzer().analyze(campaign("a", hospital="Square Hospital", patient_name="Salma Khatun"))
    text = " ".join(s.message_en + s.message_bn for s in r.signals)
    assert "documents are from 'Dhaka Medical College Hospital'." in text and "[" not in text
