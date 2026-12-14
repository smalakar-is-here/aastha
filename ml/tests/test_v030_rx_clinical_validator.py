"""Unit tests for CW-ALG v3 Bangladesh clinical prescription dosage parser & plausibility guard."""
from __future__ import annotations

import pytest

from aastha_ml.document_ai.rx_clinical_validator import (
    ClinicalPlausibilityGuard,
    ParsedPrescriptionLine,
    RxDosageParser,
)


def test_rx_dosage_parser_standard_bangladesh_formats():
    parser = RxDosageParser()

    line_bd = parser.parse_line("Tab. Napa 500mg 1+0+1 7 days")
    assert isinstance(line_bd, ParsedPrescriptionLine)
    assert line_bd.medicine_name == "Napa"
    assert line_bd.dosage_form == "Tab"
    assert line_bd.strength_mg == 500.0
    assert line_bd.strength_text == "500mg"
    assert line_bd.schedule == "1+0+1"
    assert line_bd.frequency_code == "BD"
    assert line_bd.daily_doses == 2.0
    assert line_bd.daily_dose_mg == 1000.0
    assert line_bd.duration_days == 7

    line_tds = parser.parse_line("Cap. Seclo 20mg 1+1+1 for 14 days")
    assert line_tds.medicine_name == "Seclo"
    assert line_tds.dosage_form == "Cap"
    assert line_tds.strength_mg == 20.0
    assert line_tds.schedule == "1+1+1"
    assert line_tds.frequency_code == "TDS"
    assert line_tds.daily_doses == 3.0
    assert line_tds.daily_dose_mg == 60.0
    assert line_tds.duration_days == 14

    line_od = parser.parse_line("Tab. Fexo 120mg 0+0+1 7 days")
    assert line_od.medicine_name == "Fexo"
    assert line_od.strength_mg == 120.0
    assert line_od.schedule == "0+0+1"
    assert line_od.frequency_code == "OD"
    assert line_od.daily_doses == 1.0
    assert line_od.duration_days == 7


def test_rx_dosage_parser_latin_abbreviations_and_bangla_digits():
    parser = RxDosageParser()

    od_line = parser.parse_line("Tab. Azithro 500mg OD 5 days")
    assert od_line.medicine_name == "Azithro"
    assert od_line.frequency_code == "OD"
    assert od_line.schedule == "1+0+0"
    assert od_line.daily_doses == 1.0
    assert od_line.daily_dose_mg == 500.0
    assert od_line.duration_days == 5

    bd_line = parser.parse_line("Cap. Cef-3 200mg BD 7 days")
    assert bd_line.medicine_name == "Cef-3"
    assert bd_line.frequency_code == "BD"
    assert bd_line.daily_doses == 2.0
    assert bd_line.daily_dose_mg == 400.0

    tds_line = parser.parse_line("Tab. Ace 500mg TDS ৭ দিন")
    assert tds_line.medicine_name == "Ace"
    assert tds_line.frequency_code == "TDS"
    assert tds_line.daily_doses == 3.0
    assert tds_line.duration_days == 7


def test_clean_multiclass_prescription_accepted():
    guard = ClinicalPlausibilityGuard()
    clean_rx = "\n".join(
        [
            "Cap. Seclo 20mg 1+0+1 14 days",       # PPI
            "Tab. Napa 500mg 1+1+1 5 days",        # Analgesic
            "Tab. Azithro 500mg OD 5 days",        # Antibiotic
            "Tab. Fexo 120mg 0+0+1 7 days",        # Antihistamine
        ]
    )

    report = guard.evaluate(clean_rx)
    assert report.is_plausible is True
    assert report.clinical_anomaly_score == 0.0
    assert report.anomalies == []
    assert report.duplicate_classes == {}
    assert report.class_counts == {
        "PPI": 1,
        "ANALGESIC": 1,
        "ANTIBIOTIC": 1,
        "ANTIHISTAMINE": 1,
    }


def test_duplicate_ppi_therapy_flagged_as_anomaly():
    guard = ClinicalPlausibilityGuard()
    fraud_template_rx = [
        "Cap. Seclo 20mg 1+0+1 14 days",
        "Cap. Sergel 20mg 1+0+1 14 days",
        "Tab. Maxpro 20mg 0+0+1 14 days",
        "Tab. Napa 500mg 1+0+1 5 days",
    ]

    report = guard.evaluate(fraud_template_rx)
    assert report.is_plausible is False
    assert 0.65 <= report.clinical_anomaly_score <= 1.0
    assert "PPI" in report.duplicate_classes
    assert report.duplicate_classes["PPI"] == ["Seclo", "Sergel", "Maxpro"]
    assert any(
        a.code == "DUPLICATE_THERAPEUTIC_CLASS" and a.therapeutic_class == "PPI"
        for a in report.anomalies
    )


def test_implausible_dosage_flagged():
    guard = ClinicalPlausibilityGuard()
    bad_rx = [
        "Tab. Napa 5000mg 1+0+1 7 days",
        "Cap. Losectil 20mg 1+0+0 7 days",
    ]

    report = guard.evaluate(bad_rx)
    assert report.is_plausible is False
    assert 0.70 <= report.clinical_anomaly_score <= 1.0
    codes = {a.code for a in report.anomalies}
    assert "IMPLAUSIBLE_UNIT_DOSAGE" in codes
    assert "IMPLAUSIBLE_DAILY_DOSAGE" in codes


@pytest.mark.parametrize(
    "med_pair,expected_class",
    [
        (("Tab. Napa 500mg 1+0+1", "Tab. Renova 500mg 1+0+1"), "ANALGESIC"),
        (("Tab. Azithro 500mg OD", "Cap. Cef-3 200mg BD"), "ANTIBIOTIC"),
        (("Tab. Alatrol 10mg 0+0+1", "Tab. Histacin 4mg TDS"), "ANTIHISTAMINE"),
    ],
)
def test_duplicate_other_therapeutic_classes_flagged(med_pair, expected_class):
    guard = ClinicalPlausibilityGuard()
    report = guard.evaluate(list(med_pair))
    assert report.is_plausible is False
    assert 0.50 <= report.clinical_anomaly_score <= 1.0
    assert expected_class in report.duplicate_classes
