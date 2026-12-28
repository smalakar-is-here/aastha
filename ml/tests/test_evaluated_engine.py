"""The engine "evaluated" answers like the evaluation of paper version 8, and it is the default of the service."""
import json
import pathlib

import numpy as np
import pytest

pytest.importorskip("xgboost")
from aastha_ml.case_linking.registry import FEATURES  # noqa: E402
from aastha_ml.common.schemas import CampaignIn, DocType, DocumentIn, RiskLevel, Signal  # noqa: E402
from aastha_ml.pipeline import MODEL_VERSIONS, Analyzer  # noqa: E402
from aastha_ml.risk.evaluated import INPUTS, EvaluatedEngine, script_of  # noqa: E402

CASES = json.loads((pathlib.Path(__file__).parent / "fixtures" / "evaluated_engine.json").read_text(encoding="utf-8"))["cases"]


@pytest.fixture(scope="module")
def engine():
    return EvaluatedEngine()


def test_same_answers_as_the_evaluation(engine):
    assert len(CASES) >= 30 and any(c["links"] for c in CASES)
    for c in CASES:
        rows = [dict(zip(FEATURES, p)) for p in c["pairs"]]
        matches, P = engine.match([str(i) for i in range(len(rows))], rows)
        assert sorted(m.relation for m in matches) == c["links"]
        x = engine.inputs([Signal(code=k, severity=v, message_en="", message_bn="") for k, v in c["signals"].items()], c["amount_ratio"], c["name_sim"], P, matches)
        assert np.allclose(x, c["inputs"], atol=1e-6)
        assert engine.score(x) == pytest.approx(c["score"], abs=1e-6)


def test_stronger_evidence_never_lowers_the_score(engine):
    rng = np.random.default_rng(0)
    top = np.max([c["inputs"] for c in CASES], 0) + 0.1
    for _ in range(300):
        x = rng.random(len(INPUTS)) * top
        y = x + (rng.random(len(INPUTS)) < 0.3) * rng.random(len(INPUTS)) * top
        assert engine.score(list(y)) >= engine.score(list(x)) - 1e-7


def test_route_uses_the_script(engine):
    low, high = engine.meta["route"]["bangla"]
    text = "আমার ভাই অসুস্থ, সাহায্য করুন"
    assert script_of(text) == "bangla" and script_of("Amar bhai osustho") == script_of("") == "latin"
    assert engine.route(low - 0.01, text) == RiskLevel.low
    assert engine.route((low + high) / 2, text) == RiskLevel.review
    assert engine.route(high + 0.01, text) == RiskLevel.high


def campaign(i, name, phone, cost, asked):
    return CampaignIn(campaign_id=i, text=f"Please help my brother {name}, admitted to Square Hospital for kidney transplant. We need {asked} taka.", payment_number=phone,
                      documents=[DocumentIn(doc_id=f"{i}-d", doc_type=DocType.cost_estimate, text=f"Square Hospital\nCost Estimate\nPatient Name: {name}\nDiagnosis: kidney failure\nTotal: BDT {cost}")])


def test_whole_service():
    a = Analyzer(engine="evaluated")
    clean = a.analyze(campaign("a", "Rahim Uddin", "01711000001", "5,00,000", "5,00,000"))
    other = a.analyze(campaign("b", "Kamal Hossain", "01711000001", "4,00,000", "9,00,000"))  # same number, other patient, too much money
    assert clean.risk_level == RiskLevel.low and not clean.case_matches
    assert other.risk_score > clean.risk_score and other.risk_level != RiskLevel.low
    assert [m.relation for m in other.case_matches] == ["payment_shared"] and other.case_matches[0].reasons
    assert other.model_versions["risk"] == "xgb_monotone_paper_v8"


@pytest.mark.parametrize("first, second, relation", [
    (None, None, "same_case_consistent"), ("01711000001", None, "same_case_consistent"), (None, "01711000001", "same_case_consistent"),
    ("01711000001", "01711000001", "same_case_consistent"), ("01711000001", "01811000002", "payment_redirect")])
def test_a_missing_payment_number_is_not_a_changed_one(first, second, relation):
    a = Analyzer(engine="evaluated")
    a.analyze(campaign("a", "Rahim Uddin", first, "5,00,000", "5,00,000"))
    r = a.analyze(campaign("b", "Rahim Uddin", second, "5,00,000", "5,00,000"))
    assert [m.relation for m in r.case_matches] == [relation]
    assert (r.risk_level == RiskLevel.low) == (relation == "same_case_consistent")


def test_default_engine_and_the_way_back(monkeypatch):
    monkeypatch.delenv("AASTHA_ENGINE", raising=False)
    assert Analyzer().engine_name == "evaluated" and Analyzer().versions["risk"] == "xgb_monotone_paper_v8"
    assert Analyzer(use_matcher=False).engine is None  # rules only: used by the experiments
    monkeypatch.setenv("AASTHA_ENGINE", "standard")
    assert Analyzer().engine is None and Analyzer().versions == MODEL_VERSIONS
    with pytest.raises(ValueError):
        Analyzer(engine="something")
