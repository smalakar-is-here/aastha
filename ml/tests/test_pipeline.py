import base64
import io

import numpy as np
from PIL import Image, ImageDraw

from aastha_ml.common.schemas import CampaignIn, DocType, DocumentIn, RiskLevel
from aastha_ml.common.text import main_amount, parse_amounts
from aastha_ml.document_ai.extract import extract_fields, match_hospital
from aastha_ml.pipeline import Analyzer


# ---------- text parsing ----------
def test_amounts_bangla_and_lakh():
    assert parse_amounts("BDT 4,00,000 via bKash") == [400000]
    assert parse_amounts("চিকিৎসায় ৪,০০,০০০ টাকা লাগবে") == [400000]
    assert parse_amounts("need 2.5 lakh taka urgently") == [250000]
    assert parse_amounts("প্রয়োজন ৩ লাখ টাকা") == [300000]
    assert main_amount("Room 1,000 Tk\nSurgery 2,40,000 Tk\nTotal: Tk 2,50,000") == 250000


def test_hospital_alias_bangla_and_fuzzy():
    assert match_hospital("ঢাকা মেডিকেল কলেজ হাসপাতালে ভর্তি") == "Dhaka Medical College Hospital"
    assert match_hospital("admitted at Square Hospital, Panthapath") == "Square Hospital"
    assert match_hospital("treated at NIKDU") == "National Institute of Kidney Diseases and Urology"


def test_extract_fields_from_appeal():
    f = extract_fields("Please help my brother Rahim Uddin for kidney transplant at Square Hospital. "
                       "We need BDT 4,00,000. bKash 01712345678")
    assert f.patient_name == "Rahim Uddin"
    assert f.hospital == "Square Hospital"
    assert f.amount_bdt == 400000
    assert f.diagnosis == "chronic kidney disease"
    assert f.phone_hmac and f.phone_hmac.startswith("pay_") and "01712345678" not in f.phone_hmac


# ---------- deck slide 11 scenario ----------
def _doc_image(seed: int) -> str:
    rng = np.random.default_rng(seed)
    img = Image.fromarray((rng.random((256, 256, 3)) * 255).astype("uint8"))
    ImageDraw.Draw(img).rectangle([20, 20, 120, 60], fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def test_mismatch_flagged_for_review():
    a = Analyzer()
    res = a.analyze(CampaignIn(
        campaign_id="c1",
        text="Please help my brother Rahim Uddin, admitted to Square Hospital for kidney transplant. Need BDT 4,00,000.",
        documents=[DocumentIn(doc_id="d1", doc_type=DocType.cost_estimate,
                              text="United Hospital\nPatient Name: Rahim Uddin\nKidney transplant estimate\nTotal: Tk 2,50,000")],
    ))
    codes = {s.code for s in res.signals}
    assert "HOSPITAL_MISMATCH" in codes
    assert "AMOUNT_EXCEEDS_EVIDENCE" in codes
    assert res.risk_level in (RiskLevel.review, RiskLevel.high)


def test_consistent_campaign_low_concern():
    a = Analyzer()
    res = a.analyze(CampaignIn(
        campaign_id="c1",
        text="আমার ভাই করিম মিয়া এখন ঢাকা মেডিকেল কলেজ হাসপাতালে ক্যান্সার চিকিৎসাধীন। প্রয়োজন ২ লাখ টাকা।",
        documents=[DocumentIn(doc_id="d1", doc_type=DocType.cost_estimate,
                              text="Dhaka Medical College Hospital\nরোগীর নাম: করিম মিয়া\nChemotherapy 6 cycles\nTotal: Tk 2,00,000")],
    ))
    assert res.risk_level == RiskLevel.low, res.signals


def test_document_reuse_across_identities():
    a = Analyzer()
    img = _doc_image(1)
    a.analyze(CampaignIn(campaign_id="c1", text="Help my sister Ayesha Khatun, cancer, DMCH. Need 3 lakh taka.",
                         documents=[DocumentIn(doc_id="d1", doc_type=DocType.diagnostic_report, image_b64=img)]))
    res = a.analyze(CampaignIn(campaign_id="c2", source="facebook",
                               text="Help my father Abdul Jabbar, cancer, DMCH. Need 5 lakh taka.",
                               documents=[DocumentIn(doc_id="d9", doc_type=DocType.diagnostic_report, image_b64=img)]))
    assert any(m.relation == "document_reuse" and m.campaign_id == "c1" for m in res.case_matches)
    assert res.risk_level == RiskLevel.high


def test_same_patient_repeat_campaign_not_penalized():
    a = Analyzer()
    img = _doc_image(2)
    txt = "Help my brother Rahim Uddin, kidney dialysis at NIKDU. Need 1 lakh taka."
    doc = DocumentIn(doc_id="d1", doc_type=DocType.cost_estimate,
                     text="National Institute of Kidney Diseases and Urology\nPatient: Rahim Uddin\nTotal: Tk 1,00,000",
                     image_b64=img)
    a.analyze(CampaignIn(campaign_id="c1", text=txt, documents=[doc]))
    res = a.analyze(CampaignIn(campaign_id="c2", source="ngo", text=txt.replace("1 lakh", "90,000 taka"), documents=[doc]))
    rels = {m.relation for m in res.case_matches}
    assert "same_case_consistent" in rels and "document_reuse" not in rels
    assert res.risk_level == RiskLevel.low


def test_api_roundtrip():
    from fastapi.testclient import TestClient

    from aastha_ml.api.app import app
    cl = TestClient(app)
    assert cl.get("/health").json()["status"] == "ok"
    r = cl.post("/v1/analyze/campaign", json={"campaign_id": "x1", "text": "Need BDT 50,000 for surgery at Labaid"})
    assert r.status_code == 200 and r.json()["risk_level"] in {"low_concern", "review_required", "high_concern"}
    assert cl.get("/v1/cases/x1/graph").status_code == 200


def test_cross_script_names():
    from aastha_ml.common.names import name_similarity
    assert name_similarity("নুসরাত হোসেন", "Nusrat Hossain") >= 0.75
    assert name_similarity("Md. Rahim Uddin", "রহিম উদ্দিন") >= 0.75
    assert name_similarity("করিম মিয়া", "Ayesha Khatun") < 0.5


def test_banglish_and_capitalized_names():
    assert extract_fields("URGENT! My father Jamal Sarkar needs surgery").patient_name == "Jamal Sarkar"
    assert extract_fields("Amar brother Rakib Hossain Square Hospital e vorti").patient_name == "Rakib Hossain"


def test_national_gazetteer_hospital():
    # a real district-level private hospital from the national census, not in the curated list
    from aastha_ml.document_ai.extract import _NATIONAL
    assert len(_NATIONAL) > 10000
    assert match_hospital("ভর্তি আছেন আছিয়া মেমোরিয়াল হাসপাতাল, কক্সবাজার") == "ASHIA MEMORIAL HOSPITAL"


def test_blocking_finds_reuse_without_shared_fields():
    """Candidate blocking must surface a reused image even when hospital/name/payment all differ."""
    from aastha_ml.case_linking.registry import CaseRegistry
    a = Analyzer(registry=CaseRegistry())
    img = _doc_image(5)
    a.analyze(CampaignIn(campaign_id="c1", text="Help my sister Ayesha Khatun, Square Hospital. Need 3 lakh taka.",
                         documents=[DocumentIn(doc_id="d1", doc_type=DocType.diagnostic_report, image_b64=img)]))
    rec, _, _ = a.build_record(CampaignIn(campaign_id="c2", text="Help my father Abdul Jabbar at Labaid. Need 5 lakh taka.",
                                          documents=[DocumentIn(doc_id="d9", doc_type=DocType.diagnostic_report, image_b64=img)]))
    assert "c1" in a.registry.candidates(rec)


def test_truncated_and_partial_hospital_names():
    # OCR cut the letterhead at the page edge; must not fall to another "National ... Institute"
    assert match_hospital("National Institute of Kidney Diseases and Ur\nCOST ESTIMATE") == \
        "National Institute of Kidney Diseases and Urology"
    assert match_hospital("National Institute of cancer Research and Hc\nCOST ESTIMATE") == \
        "National Institute of Cancer Research and Hospital"


def test_ocr_bangla_amount_reconciliation():
    from aastha_ml.common.text import amount_variants, reconcile_bill
    assert 825000 in amount_variants("৮০২৫০০০০")          # EasyOCR: commas read as ০
    assert 825000 in amount_variants("৮0২৫7০০০")           # Tesseract: commas read as 7
    assert amount_variants("১৭৪[০০০") == [174000]          # bracket = surviving separator
    easyocr_out = "নিউরোসার্জারিৎ ৭৪০০০০ টাকা\nএমআরআই০ৎ ১০৭৪০০০০ টাকা\nআইসিইউ০ ৫০৭৭০ooo টাকা\nমোটৎ ৮০২৫০০০০ টাকা"
    assert reconcile_bill(easyocr_out) == (825000.0, True)
    # clean bill whose items do NOT add up -> total kept, arithmetic flagged
    assert reconcile_bill("Room: Tk 1,000\nSurgery: Tk 2,40,000\nTotal: Tk 2,50,000") == (250000.0, False)


def test_ocr_amount_spaces_as_lost_commas():
    from aastha_ml.common.text import reconcile_bill
    blurry = "কেমোথেরাপি: ১ ৪৪,০০০ টাকা\nপেট-সিটি স্ক্যান: ৩ ৩৮ ০০০ টাকা\nওষুধ: ৯৩ ০০০ টাকা\nমোট: ৫,৭৫ ০০০ টাকা"
    assert reconcile_bill(blurry) == (575000.0, True)


def test_space_join_requires_valid_grouping():
    from aastha_ml.common.text import amount_variants
    assert amount_variants("৩ ৩৮ ০০০") == [338000]
    assert amount_variants("8 2,000") == [2000]   # "Dialysis x8 2,000 Tk" must not become 82,000


def test_phone_on_total_line_is_not_amount():
    from aastha_ml.common.text import main_amount
    t = "URGENT! Total cost BDT 4,85,000. Any amount helps. Nagad 01731154188"
    assert main_amount(t) == 485000
    assert main_amount("মোট খরচ ২,৭০,০০০ টাকা। বিকাশ: ০১৫৯০৮৩০১৬৬") == 270000


def test_generic_hospital_mention_is_not_a_name():
    from aastha_ml.document_ai.extract import match_hospital
    assert match_hospital("তিনি এখন একটি হাসপাতালে ভর্তি") is None
    assert match_hospital("সে এখন রহমান জেনারেল হাসপাতালে ভর্তি") == "রহমান জেনারেল হাসপাতাল"
    assert match_hospital("Patient admitted to Sunrise Care Hospital yesterday") == "Sunrise Care Hospital"
