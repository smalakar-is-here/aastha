"""BanglaBERT named-entity tagger (PER / ORG / LOC), fine-tuned on B-NER + BLUGE.

Test micro-F1: B-NER 0.858, BLUGE 0.752 (results/ner/ner_banglabert_full/ner_banglabert.json).
Used by extract_fields to fill the patient name / hospital when the rules find nothing. Rules stay first:
they are exact on known templates and gazetteer names; NER covers free-form Bangla appeals.

Model directory: $AASTHA_NER_MODEL, else $AASTHA_MODELS_DIR/ner_banglabert, else ml/models/ner_banglabert.
Disabled (returns no entities) when the model or torch/transformers is missing, or AASTHA_NER=0.
"""
from __future__ import annotations

import os
import re
from functools import lru_cache

from ..models_dir import model_path

VERSION = "banglabert-ner-v1"
_BN = re.compile(r"[ঀ-৿]")
# words and punctuation as separate tokens, like the training data ("লিমন", "।")
_WORD = re.compile(r"[ঀ-৿‌‍]+|[A-Za-z]+|\d+(?:[.,]\d+)*|[^\s\w]", re.UNICODE)
MAX_WORDS = 160  # one window; longer appeals are processed in chunks


@lru_cache(maxsize=1)
def _load():
    if os.environ.get("AASTHA_NER", "1") == "0":
        return None
    path = os.environ.get("AASTHA_NER_MODEL") or model_path("ner_banglabert")
    if not path or not os.path.isdir(path):
        return None
    try:
        os.environ.setdefault("USE_HUB_KERNELS", "NO")
        import torch
        from transformers import AutoModelForTokenClassification, AutoTokenizer
    except ImportError:
        return None
    torch.set_num_threads(int(os.environ.get("AASTHA_TORCH_THREADS", "2")))
    tok = AutoTokenizer.from_pretrained(path)
    model = AutoModelForTokenClassification.from_pretrained(path).eval()
    return tok, model


def available() -> bool:
    return _load() is not None


def entities(text: str) -> list[tuple[str, str]]:
    """[(type, surface text)] in order of appearance. Empty if NER is unavailable or the text has no Bangla."""
    if not text or not _BN.search(text):
        return []
    loaded = _load()
    if loaded is None:
        return []
    import torch

    tok, model = loaded
    words = _WORD.findall(text)
    labels = model.config.id2label
    out: list[tuple[str, str]] = []
    for s in range(0, len(words), MAX_WORDS):
        chunk = words[s:s + MAX_WORDS]
        enc = tok(chunk, is_split_into_words=True, truncation=True, max_length=512, return_tensors="pt")
        with torch.no_grad():
            pred = model(**enc).logits.argmax(-1)[0].tolist()
        tags, prev = ["O"] * len(chunk), None
        for k, wid in enumerate(enc.word_ids(0)):
            if wid is not None and wid != prev:
                tags[wid] = labels[pred[k]]
            prev = wid
        cur: list[str] = []
        typ = None
        for w, t in zip(chunk + ["."], tags + ["O"]):
            if t.startswith("I-") and typ == t[2:]:
                cur.append(w)
                continue
            if cur:
                out.append((typ, " ".join(cur)))
            cur, typ = ([w], t[2:]) if t != "O" else ([], None)
    return out


# pronouns and kinship words BLUGE-style annotation marks as PER; never a patient name
_NOT_NAME = set("তিনি তার তাঁর তাদের তারা আমি আমার আমরা আমাদের সে উনি ওনার তুমি আপনি আপনার মা বাবা ভাই বোন ছেলে মেয়ে "
                "স্বামী স্ত্রী দাদা দাদি নানা নানি চাচা চাচী মামা খালা ফুফু রোগী ডাক্তার".split())


def person_name(ents: list[tuple[str, str]]) -> str | None:
    """Most name-like PER entity: multi-word first, skipping pronouns and kinship words."""
    cands = [e for t, e in ents if t == "PER" and e.split()[0] not in _NOT_NAME and len(e) >= 3]
    if not cands:
        return None
    multi = [c for c in cands if len(c.split()) >= 2]
    return (multi or cands)[0]


_HOSP_WORD = re.compile(r"হাসপাতাল|মেডিকেল|ক্লিনিক|ইনস্টিটিউট|হেলথ|ডায়াগনস্টিক|hospital|medical|clinic", re.IGNORECASE)


def hospital_names(ents: list[tuple[str, str]]) -> list[str]:
    """ORG entities that look like health facilities."""
    return [e for t, e in ents if t == "ORG" and _HOSP_WORD.search(e)]
