"""Smoke tests for the fine-tuned models; skipped when the artifacts are not installed (see models_dir.py)."""

import pytest

from aastha_ml.models_dir import model_path


@pytest.mark.skipif(not model_path("ner_banglabert"), reason="NER model not installed")
def test_ner_fills_name_and_hospital(monkeypatch):
    monkeypatch.setenv("AASTHA_NER", "1")
    from aastha_ml.nlp import ner

    ner._load.cache_clear()
    ents = ner.entities("আমার ভাই রফিকুল ইসলাম ঢাকা মেডিকেল কলেজ হাসপাতালে ভর্তি আছেন।")
    assert ner.person_name(ents) and "রফিকুল" in ner.person_name(ents)
    ner._load.cache_clear()


@pytest.mark.skipif(not model_path("hw_medicine_cls"), reason="handwriting models not installed")
def test_handwriting_word_mode():
    from PIL import Image, ImageDraw

    from aastha_ml.document_ai import handwriting

    img = Image.new("RGB", (240, 80), "white")
    ImageDraw.Draw(img).text((10, 30), "Napa", fill="black")
    out = handwriting.read(img, "word")
    assert out["mode"] == "word" and isinstance(out["text"], str)
    assert len(out["medicine_candidates"]) == 5 and out["medicine_candidates"][0]["generic"] is not None
