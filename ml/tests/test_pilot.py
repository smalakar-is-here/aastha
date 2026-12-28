"""The kit for the test on real appeals (pilot/pilot.py), against the real service."""
import csv
import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aastha_ml.api import app as service
from aastha_ml.common.stats import share
from aastha_ml.pipeline import Analyzer

spec = importlib.util.spec_from_file_location("pilot", Path(__file__).parents[1] / "pilot/pilot.py")
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)

ROWS = [  # invented
    ["আমার বাবা রফিক আহমেদ অসুস্থ। কিডনি রোগ। বিকাশ ০১৭১১-০০০০০১, facebook.com/rafiq.ahmed", "রফিক আহমেদ", "", "Dhaka Medical College Hospital", "২,৫০,০০০", "", "01711000001", "", ""],
    ["Help Salma Khatun. Call her brother Jamal Uddin, a@b.com", "Salma Khatun", "Jamal Uddin", "", "90000", "Cancer", "", "medical", ""],
    ["=1+1 please help", "", "", "", "", "", "", "", ""]]


@pytest.fixture
def folder(tmp_path, monkeypatch):
    a = Analyzer()
    monkeypatch.setattr(service, "analyzer", a)
    client = TestClient(service.app)

    def call(url, key, method="GET", body=None):
        r = client.request(method, url.removeprefix("http://ml"), json=body)
        assert r.status_code < 300, r.text
        return r.json() if r.content else {}

    monkeypatch.setattr(pilot, "call", call)
    pilot.main(["template", "--folder", str(tmp_path)])
    with (tmp_path / "appeals.csv").open("a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(ROWS)
    yield tmp_path
    assert not a.registry.cases  # nothing about the people stays in the service


def fill(path, column, values):
    rows = pilot.read_csv(path)
    for r in rows:
        r[column] = values.get(r["number"], r[column])
    with path.open("w", encoding="utf-8", newline="") as f:  # as a German or French Excel saves it
        w = csv.DictWriter(f, rows[0], delimiter=";")
        w.writeheader()
        w.writerows(rows)


def test_the_whole_study(folder, capsys):
    run = [["score", "http://ml"], ["sheets"], ["report"]]
    for step in run[:2]:
        pilot.main([*step, "--folder", str(folder)])
    answers = json.loads((folder / "private/answers.json").read_text(encoding="utf-8"))
    assert list(answers) == ["A002", "A003", "A004"]  # A001 is the example

    one, two = ((folder / f"reviewer_{i}.csv").read_text(encoding="utf-8-sig") for i in (1, 2))
    for secret in ("রফিক", "আহমেদ", "Salma", "Khatun", "Jamal", "০১৭১১", "01711", "a@b.com", "facebook", "concern", "review_required"):
        assert secret not in one + two, secret
    assert "কিডনি রোগ" in one and "২,৫০,০০০" in one and "'=1+1" in one
    assert "review_required" not in capsys.readouterr().out  # not on the screen either

    with pytest.raises(SystemExit, match="A00"):
        pilot.main(["report", "--folder", str(folder)])
    with pytest.raises(SystemExit, match="may be filled in"):
        pilot.main(["sheets", "--folder", str(folder)])
    fill(folder / "reviewer_1.csv", "verdict", {"A002": "genuine", "A003": "faulty", "A004": "unsure"})
    fill(folder / "reviewer_2.csv", "verdict", {"A002": "genuine", "A003": "genuine", "A004": "unsure"})
    pilot.main(["report", "--folder", str(folder)])
    assert not (folder / "report.md").exists()
    fill(folder / "disagreements.csv", "agreed", {"A003": "Faulty"})
    pilot.main(["report", "--folder", str(folder)])
    text = (folder / "report.md").read_text(encoding="utf-8")
    assert "3 appeals: 1 genuine, 1 faulty, 1 unsure" in text and "agreed on 2 of 3" in text
    assert "Faulty appeals sent to a person (review or high): 1 of 1 = 100% (95% interval 21% to 100%)" in text
    assert "Salma" not in text and "wide" in text


def test_kappa():
    pairs = [("genuine", "genuine")] * 20 + [("genuine", "faulty")] * 5 + [("faulty", "genuine")] * 10 + [("faulty", "faulty")] * 15
    assert round(pilot.kappa(pairs), 4) == 0.4  # the textbook example
    assert pilot.kappa([("genuine", "genuine")] * 3) is None


def test_unclear_input_is_refused(folder):
    (folder / "appeals.csv").write_text(",".join(pilot.COLUMNS) + "\nhelp,,,,,,,,missing.jpg\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="files/missing.jpg is missing"):
        pilot.main(["score", "http://ml", "--folder", str(folder)])
    (folder / "appeals.csv").write_text(",".join(pilot.COLUMNS) + "\nhelp,,,,,,,,../appeals.csv\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="is missing"):
        pilot.main(["score", "http://ml", "--folder", str(folder)])
    (folder / "appeals.csv").write_bytes("text\nসাহায্য".encode("utf-16"))
    with pytest.raises(SystemExit, match="UTF-8"):
        pilot.main(["score", "http://ml", "--folder", str(folder)])


def test_share_of_nothing():
    assert pilot.percent(share(0, 0)) == "no cases"
