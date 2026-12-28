"""Handwritten prescription reading (BD doctors' handwriting).

Two fine-tuned models (real data, see ml/STATE.md):
- medicine-name classifier, ConvNeXt-tiny on Doctor's Handwritten Prescription BD (78 brands):
  test top-1 0.925 +/- 0.005 (results/handwriting/hw_cls_dhp_full/hw_cls_dhp.json)
- TrOCR-small fine-tuned on RxHandBD handwritten words: exact 0.536, CER 0.237
  (results/handwriting/hw_trocr_small_full/hw_trocr_rxhand.json)

Page mode finds word boxes with EasyOCR's CRAFT detector (already used for printed OCR), then reads each box.
Artifacts: $AASTHA_MODELS_DIR/{hw_medicine_cls,trocr_rxhand}/ (see models_dir.py).
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

from ..models_dir import model_path

VERSION = "convnext-medcls-v1+trocr-small-rxhand-v1"
MEDICINE_MIN_PROB = 0.80  # page mode: only report a medicine when the classifier is this sure
SNAP_MIN_RATIO = 88  # lexicon suggestion only for close matches (39% of real test words are not in any lexicon)
MAX_BOXES = 80


def _torch():
    os.environ.setdefault("USE_HUB_KERNELS", "NO")
    import torch

    torch.set_num_threads(int(os.environ.get("AASTHA_TORCH_THREADS", "2")))
    return torch


@lru_cache(maxsize=1)
def _classifier():
    path = model_path("hw_medicine_cls")
    if not path:
        return None
    try:
        torch = _torch()
        from torchvision import models
    except ImportError:
        return None
    meta = json.loads(Path(path, "meta.json").read_text(encoding="utf-8"))
    ck = torch.load(os.path.join(path, "model.pt"), map_location="cpu", weights_only=True)
    m = models.convnext_tiny(weights=None)
    m.classifier[2] = torch.nn.Linear(m.classifier[2].in_features, len(meta["classes"]))
    m.load_state_dict(ck["state_dict"])
    return m.eval(), meta


@lru_cache(maxsize=1)
def _trocr():
    path = model_path("trocr_rxhand")
    if not path:
        return None
    try:
        _torch()
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel
    except ImportError:
        return None
    proc = TrOCRProcessor.from_pretrained(path)
    model = VisionEncoderDecoderModel.from_pretrained(path).eval()
    lex_file = os.path.join(path, "lexicon.json")
    lex = json.loads(Path(lex_file).read_text(encoding="utf-8")) if os.path.exists(lex_file) else []
    return proc, model, lex


def available() -> dict[str, bool]:
    return {"medicine_classifier": _classifier() is not None, "word_reader": _trocr() is not None}


def _letterbox(img: Image.Image, size: int = 224) -> Image.Image:
    g = ImageOps.grayscale(img)
    g.thumbnail((size, size))
    canvas = Image.new("L", (size, size), 255)
    canvas.paste(g, ((size - g.width) // 2, (size - g.height) // 2))
    return canvas.convert("RGB")


def classify_medicines(crops: list[Image.Image], k: int = 5) -> list[list[dict]]:
    """Top-k medicine brands per word crop: [{name, generic, prob}]."""
    loaded = _classifier()
    if loaded is None:
        raise RuntimeError("medicine classifier not installed (hw_medicine_cls)")
    import numpy as np

    torch = _torch()
    model, meta = loaded
    mean = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
    x = torch.stack([(torch.from_numpy(np.asarray(_letterbox(c), dtype=np.float32) / 255.0)
                      .permute(2, 0, 1) - mean) / std for c in crops])
    with torch.no_grad():
        prob = model(x).softmax(-1)
    top = prob.topk(min(k, prob.shape[1]), dim=1)
    cls, gen = meta["classes"], meta.get("generic", {})
    return [[{"name": cls[i], "generic": gen.get(cls[i]), "prob": round(float(p), 4)}
             for p, i in zip(ps.tolist(), ix.tolist())] for ps, ix in zip(top.values, top.indices)]


def read_words(crops: list[Image.Image]) -> list[dict]:
    """TrOCR on word crops: [{text, confidence, lexicon_match}]."""
    loaded = _trocr()
    if loaded is None:
        raise RuntimeError("handwriting word reader not installed (trocr_rxhand)")
    torch = _torch()
    proc, model, lex = loaded
    px = proc(images=[c.convert("RGB") for c in crops], return_tensors="pt").pixel_values
    with torch.no_grad():
        out = model.generate(px, max_new_tokens=24, num_beams=4, return_dict_in_generate=True, output_scores=True)
    texts = [t.strip() for t in proc.batch_decode(out.sequences, skip_special_tokens=True)]
    confs = out.sequences_scores.exp().tolist() if getattr(out, "sequences_scores", None) is not None else [None] * len(texts)
    res = []
    for t, c in zip(texts, confs):
        match = None
        if lex and t:
            from rapidfuzz import fuzz, process

            hit = process.extractOne(t.lower(), [w.lower() for w in lex], scorer=fuzz.ratio, score_cutoff=SNAP_MIN_RATIO)
            if hit:
                match = lex[hit[2]]
        res.append({"text": t, "confidence": round(c, 4) if c is not None else None, "lexicon_match": match})
    return res


def _boxes(img: Image.Image) -> list[tuple[int, int, int, int]]:
    """Word/line boxes (x0, y0, x1, y1) from EasyOCR's CRAFT detector, reading order."""
    import numpy as np

    from . import ocr

    reader = ocr._easyocr_reader()
    horizontal, _ = reader.detect(np.asarray(img.convert("RGB")))
    boxes = [(int(x0), int(y0), int(x1), int(y1)) for x0, x1, y0, y1 in horizontal[0]]
    boxes = [b for b in boxes if b[2] - b[0] >= 8 and b[3] - b[1] >= 8]
    boxes.sort(key=lambda b: (round(b[1] / 25), b[0]))  # rows of ~25 px, then left to right
    return boxes[:MAX_BOXES]


def read(img: Image.Image, mode: str = "auto") -> dict:
    """mode: word (one word crop) | medicine (crop of a medicine name) | page (whole prescription) | auto."""
    if mode == "auto":
        mode = "page" if max(img.size) > 600 else "word"
    if mode == "medicine":
        return {"mode": mode, "medicine_candidates": classify_medicines([img])[0]}
    if mode == "word":
        w = read_words([img])[0]
        meds = classify_medicines([img])[0] if _classifier() else []
        return {"mode": mode, **w, "medicine_candidates": meds}
    if mode != "page":
        raise ValueError(f"unknown mode {mode}")
    boxes = _boxes(img)
    crops = [img.crop(b) for b in boxes]
    words = read_words(crops) if crops else []
    meds = classify_medicines(crops, k=1) if crops and _classifier() else [[] for _ in crops]
    out_words, medicines = [], []
    for b, w, m in zip(boxes, words, meds):
        item = {**w, "box": list(b)}
        if m and m[0]["prob"] >= MEDICINE_MIN_PROB:
            item["medicine"] = m[0]
            medicines.append({**m[0], "box": list(b)})
        out_words.append(item)
    return {"mode": mode, "text": " ".join(w["text"] for w in out_words), "words": out_words, "medicines": medicines}
