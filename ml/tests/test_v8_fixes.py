"""Corrections of 2026-12-26: names with titles, names across scripts, contact details in stored text, missing secret key."""
import logging

import pytest

from aastha_ml.common import ids
from aastha_ml.common.names import name_similarity, skeleton
from aastha_ml.common.schemas import CampaignIn, DocType, DocumentIn
from aastha_ml.common.text import mask_contacts
from aastha_ml.document_ai.extract import extract_fields, match_diagnosis
from aastha_ml.pipeline import Analyzer


# ---------- the name in the appeal ----------
@pytest.mark.parametrize("text, name", [
    ("Please help my brother Md. Habib Ali, admitted to Square Hospital.", "Habib Ali"),
    ("Please help my mother Mst. Rahela Begum, admitted to Square Hospital.", "Rahela Begum"),
    ("Please help my father M. A. Karim, admitted to Square Hospital.", "M. A. Karim"),
    ("Please help my brother Rahim Uddin for kidney transplant.", "Rahim Uddin"),
    ("আমার ভাই মো. রফিকুল ইসলাম এখন হাসপাতালে ভর্তি।", "রফিকুল ইসলাম"),
    ("আমার ভাই মোঃ রফিকুল ইসলাম এখন হাসপাতালে ভর্তি।", "রফিকুল ইসলাম"),
    ("আমার মা রাহেলা বেগম গুরুতর অসুস্থ।", "রাহেলা বেগম"),
])
def test_name_after_title(text, name):
    assert extract_fields(text).patient_name == name


# ---------- the same person in two scripts ----------
@pytest.mark.parametrize("a, b", [
    ("Sumaiya Roy", "সুমাইয়া রায়"),
    ("Md. Rafiqul Islam", "মোঃ রফিকুল ইসলাম"),
    ("Rafiqul Islam", "মো. রফিকুল ইসলাম"),
    ("Mst. Ayesha Khatun", "মোছাঃ আয়েশা খাতুন"),
    ("Barua Priya", "প্রিয়া বড়ুয়া"),
    ("AKM Nurul Haque", "এ কে এম নুরুল হক"),
    ("Nusrat Hossain", "নুসরাত হোসেন"),
    ("Md. Habib Ali", "Habib Aly"),
])
def test_same_person(a, b):
    assert name_similarity(a, b) >= 0.8
    assert name_similarity(b, a) == name_similarity(a, b)


@pytest.mark.parametrize("a, b", [
    ("Rahim Uddin", "করিম উদ্দিন"),
    ("Ayesha Khatun", "রাবেয়া খাতুন"),
    ("Kamal Hossain", "Jahid Hossain"),
    ("Sumaiya Roy", "প্রিয়া রায়"),
])
def test_other_person(a, b):
    assert name_similarity(a, b) < 0.75


def test_part_of_a_name_contradicts_nothing_and_proves_nothing():
    assert 0.75 <= name_similarity("Sumaiya", "সুমাইয়া রায়") < 0.8


def test_titles_do_not_count_as_shared_name():
    assert skeleton("মোঃ রায়হান") == skeleton("Raihan")


# ---------- contact details ----------
@pytest.mark.parametrize("text", [
    "bKash 01712345678", "bKash 01712-345678", "Nagad: +880 1712 345 678", "বিকাশ ০১৭১২৩৪৫৬৭৮", "বিকাশ ০১৭১২-৩৪৫৬৭৮",
    "017 1234 5678 (personal)", "A/C 1234 5678 9012", "account no: 20501234567890", "হিসাব নম্বর ১২৩৪৫৬৭৮৯০১২৩", "NID 1990123456789",
    "write to help.rahim@example.com",
])
def test_contacts_are_covered(text):
    out = mask_contacts(text)
    assert "•" in out and "@" not in out
    assert not any(c.isdigit() for c in out)


def test_amounts_dates_and_ages_stay():
    t = "Age 45, need BDT 4,00,000 (৪,০০,০০০ টাকা) or 400000 taka by 2026-12-26, bed 12."
    assert mask_contacts(t) == t


def test_record_keeps_no_number_and_still_finds_the_repost():
    a = Analyzer(use_matcher=False)
    text = "Please help my brother Md. Habib Ali, heart bypass at Square Hospital. We cannot pay alone. Need 3 lakh taka. bKash {}"
    doc = [DocumentIn(doc_id="d1", doc_type=DocType.cost_estimate, text="Square Hospital\nPatient Name: Md. Habib Ali\nBypass surgery\nTotal: Tk 3,00,000")]
    a.analyze(CampaignIn(campaign_id="c1", text=text.format("01712345678"), documents=doc))
    res = a.analyze(CampaignIn(campaign_id="c2", text=text.format("01898765432"), documents=doc))
    assert "01712345678" not in a.registry.cases["c1"].text and "•" in a.registry.cases["c1"].text
    assert "PAYMENT_REDIRECT" in {s.code for s in res.signals}


def test_missing_key_is_reported(monkeypatch, caplog):
    monkeypatch.delenv("AASTHA_HMAC_KEY", raising=False)
    monkeypatch.setattr(ids, "_warned", False)
    with caplog.at_level(logging.WARNING):
        ids.hmac_id("01712345678")
        ids.hmac_id("01712345678")
    assert sum("AASTHA_HMAC_KEY" in r.getMessage() for r in caplog.records) == 1


# ---------- illness words in the name of a hospital ----------
@pytest.mark.parametrize("text, illness", [
    ("আমার স্ত্রী নীলা চৌধুরী এখন জাতীয় কিডনি রোগ ও ইউরোলজি ইনস্টিটিউট-এ ভর্তি। ডাক্তার বলেছেন হার্টের বাইপাস সার্জারি জরুরি।", "heart disease"),
    ("জাতীয় ক্যান্সার গবেষণা ইনস্টিটিউট ও হাসপাতাল-এ হার্টের বাইপাস সার্জারি করতে ৩,২০,০০০ টাকা প্রয়োজন।", "heart disease"),
    ("Amar daughter National Institute of Cancer Research and Hospital e vorti, heart bypass surgery lagbe.", "heart disease"),
    ("National Institute of Cancer Research and Hospital\nCOST ESTIMATE\nPatient Name: Rahim Uddin\nBed charge: Tk 20,000", None),
    ("Nationa1 lnstitute of Cancer Research and Hospita1\nDiagnosis: Liver Cirrhosis", "liver disease"),
    ("Ahsania Mission Cancer and General Hospital\nDx: stroke", "brain disease"),
    ("Kidney Foundation Hospital and Research Institute\nFracture of the left leg", "accident injury"),
    ("He was taken to hospital for cancer treatment", "cancer"),
    ("My father has cancer and is admitted to Square Hospital", "cancer"),
    ("Dialysis at the Kidney Foundation, he has chronic kidney disease", "chronic kidney disease"),
    ("ক্যান্সার হাসপাতালে ভর্তি, ব্রেইন টিউমার অপারেশন লাগবে", "brain disease"),
    ("আমার বন্ধু ইঞ্জিনিয়ারিং বিভাগের ছাত্র, সবাই সাহায্য করুন", None),
    ("আমার বাবার হার্টে রিং পরাতে হবে", "heart disease"),
    ("ব্লাডক্যান্সারে আক্রান্ত", "cancer"),
])
def test_illness_is_not_read_from_the_name_of_the_hospital(text, illness):
    assert match_diagnosis(text) == illness
