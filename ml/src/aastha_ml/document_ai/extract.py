"""Field extraction from appeal text and document text (v0: rules + gazetteer + fuzzy match).

v1 will replace/augment the name and diagnosis extraction with a fine-tuned BanglaBERT NER model;
the function signature stays the same.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from rapidfuzz import fuzz, process

from ..common.ids import hmac_id
from ..common.schemas import ExtractedFields
from ..common.text import find_phones, main_amount, normalize
from .gazetteer import DIAGNOSES, HOSPITALS

_HOSP_ALIASES = {alias.lower(): canon for canon, al in HOSPITALS.items() for alias in [canon, *al]}
_DIAG_ALIASES = {alias.lower(): canon for canon, al in DIAGNOSES.items() for alias in [canon, *al]}

_HOSP_SPAN = re.compile(
    r"((?:[A-Z][\w.'-]*\s+){1,6}(?:Hospital|Medical College Hospital|Clinic|Institute[\w\s]*?|Medical University))"
    r"|((?:[ঀ-৿]+\s+){1,6}(?:হাসপাতাল|ক্লিনিক|ইনস্টিটিউট))"
)
# words that end a hospital name when scanning backwards from "হাসপাতাল"/"Hospital" ("তিনি এখন একটি হাসপাতালে" is
# a generic mention, not a name)
_SPAN_STOP = set("তিনি সে উনি এখন বর্তমানে একটি একটা এক কোন কোনো স্থানীয় একজন আমার তার তাঁর এই ওই সেই ও এবং "
                 "থেকে জন্য আছেন আছে ভর্তি হয়েছে নিয়ে গিয়েছে বড় সরকারি বেসরকারি the a an at in to from local".split())


def _clean_span(span: str) -> str | None:
    words = span.split()
    for i in range(len(words) - 2, -1, -1):  # last word is the keyword itself
        if words[i].lower().strip(".,") in _SPAN_STOP:
            words = words[i + 1:]
            break
    return " ".join(words) if len(words) >= 2 else None


_NAME_PATTERNS = [
    re.compile(r"(?:patient(?:'s)? name|name of patient|patient)\s*[:\-]\s*(?:mr\.?|mrs\.?|ms\.?|md\.?\s)?\s*([A-Za-z][A-Za-z .]{2,40}?)(?=\s*(?:,|\n|age|বয়স|$|\|))", re.IGNORECASE),
    re.compile(r"(?:রোগীর নাম|রোগী)\s*[:\-]\s*([ঀ-৿ ]{2,40}?)(?=\s*(?:,|\n|বয়স|$|\|))"),
    # a title ("Md.", "মো.") and initials ("M. A.") may stand before the name
    re.compile(r"(?:(?i:my|amar|amr)\s+(?i:brother|sister|father|mother|son|daughter|husband|wife|friend|vai|bhai|bon|baba|ma|chele|meye))\s+"
               r"(?:(?i:md|mohd|mst|mrs|mr|ms|dr)\b\.?\s+)?((?:[A-Z]\.\s*){0,3}[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})"),
    re.compile(r"(?:আমার (?:ভাই|বোন|বাবা|মা|ছেলে|মেয়ে|স্বামী|স্ত্রী))\s+"
               r"(?:(?:মোঃ|মো|মোছাঃ|মোছা|মোসাঃ|মোসা|মিসেস|জনাব|ডাঃ|ডা)\.?\s+)?((?:[ঀ-৿]{1,4}\.\s*){0,3}[ঀ-৿]+(?:\s+[ঀ-৿]+){0,2}?)(?=\s*(?:এর|কে|এখন|গুরুতর|,|।))"),
]
_DATE_RE = re.compile(r"\b(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{4}-\d{2}-\d{2})\b")


# Facility-type / place-type words. An alias made only of these ("care hospital", "general hospital",
# "সদর হাসপাতাল") names a kind of facility, not one facility, so it must not match by substring.
_GENERIC_WORDS = set("""
hospital hospitals clinic clinics care general medical college centre center health complex diagnostic diagnostics
specialized specialised speciality specialty community family maternity nursing home private public government govt district upazila union sadar city
modern new central national islamia islami popular general's and & of the ltd limited sub unit ward institute
হাসপাতাল ক্লিনিক মেডিকেল কলেজ সদর জেনারেল স্বাস্থ্য কমপ্লেক্স কেন্দ্র ডায়াগনস্টিক সেন্টার উপজেলা জেলা ইউনিয়ন মা শিশু
""".split())


def _is_generic(alias: str) -> bool:
    words = [w.strip(".,()-") for w in alias.split()]
    return not words or all(w in _GENERIC_WORDS for w in words)


def _load_national() -> dict[str, str]:
    """14k real facilities (NHFCBD-2025): English + Bangla names -> canonical English name."""
    path = Path(__file__).parent / "data" / "hospitals_bd.json"
    if not path.exists():
        return {}
    out: dict[str, str] = {}
    for f in json.loads(path.read_text(encoding="utf-8"))["facilities"]:
        canon = f["name"]
        for raw in (canon, f.get("name_bn")):
            if not raw:
                continue
            n = normalize(raw).lower()
            short = re.split(r"\s*[,(]|\s+-\s+", n)[0].strip()  # "x hospital, pabna sadar" -> "x hospital"
            for alias in {n, short}:
                if len(alias) >= 10 and alias not in _HOSP_ALIASES and not _is_generic(alias):
                    out.setdefault(alias, canon)
    return out


_NATIONAL = _load_national()
_CURATED_SORTED = sorted((a for a in _HOSP_ALIASES if len(a) >= 4), key=len, reverse=True)
_NATIONAL_SORTED = sorted(_NATIONAL, key=len, reverse=True)
_ALL_ALIASES = {**_NATIONAL, **_HOSP_ALIASES}
_ALL_KEYS = list(_ALL_ALIASES)


def _bounded(low: str, i: int, j: int) -> bool:
    """Alias at low[i:j] starts and ends on word boundaries (no 'abc hospital' inside 'xabc hospital')."""
    return (i == 0 or not low[i - 1].isalnum()) and (j == len(low) or not low[j].isalnum())


def match_hospital(text: str, threshold: int = 90) -> str | None:
    t = normalize(text)
    low = t.lower()
    # 1) curated aliases (well-known hospitals, abbreviations like DMCH), longest first
    for alias in _CURATED_SORTED:
        if alias in low:
            return _HOSP_ALIASES[alias]
    # 2) national facility census (14k names, English + Bangla), longest first
    for alias in _NATIONAL_SORTED:
        i = low.find(alias)
        if i >= 0 and _bounded(low, i, i + len(alias)):
            return _NATIONAL[alias]
    # 3) fuzzy: document header lines first (letterheads), then hospital-like spans.
    #    Strict ratio (token_set_ratio matched "National Institute" to ANY "National ... Institute"),
    #    plus a prefix ratio for names cut off by the page edge / OCR ("...Diseases and Ur").
    headers = [ln.strip() for ln in (text or "").splitlines()[:3] if len(ln.strip()) >= 10]
    for cand in headers:
        hit = _fuzzy_hospital(normalize(cand), threshold)
        if hit:
            return hit
    for m in _HOSP_SPAN.finditer(t):
        span = _clean_span((m.group(1) or m.group(2)).strip())
        if span:
            return _fuzzy_hospital(span, threshold) or span  # unknown hospital: return the cleaned raw span
    return None


def _prefix_ratio(q: str, c: str, **_) -> float:
    return fuzz.ratio(q, c[: len(q)]) if len(c) >= len(q) else 0.0


def _distinct(s: str) -> str:
    return " ".join(w for w in s.split() if w.strip(".,()-") not in _GENERIC_WORDS)


def _same_distinct(q: str, c: str, n: int) -> bool:
    """A shared generic tail ("... জেনারেল হাসপাতাল") must not carry the score: the distinctive
    words have to agree too (রহমান vs হারুন fails). Truncated queries compare to the prefix."""
    dq, dc = _distinct(q), _distinct(c)
    if not dq:
        return True
    if not dc:  # query names a specific place, candidate is a generic facility name
        return False
    return fuzz.ratio(dq, dc[: len(dq)] if n else dc) >= 85


def _fuzzy_hospital(span: str, threshold: int = 90) -> str | None:
    s = span.lower()
    for scorer, cutoff, prefix in ((fuzz.ratio, threshold, 0), (_prefix_ratio, 92, 1)):
        if prefix and len(s) < 20:  # truncated name: compare with the same-length prefix of each alias
            break
        for key, _score, _i in process.extract(s, _ALL_KEYS, scorer=scorer, score_cutoff=cutoff, limit=10):
            if _same_distinct(s, key, prefix):
                return _ALL_ALIASES[key]
    return None


# The name of a hospital often contains an illness ("National Institute of Kidney Diseases", "ক্যান্সার হাসপাতাল"). It says where
# somebody is treated, not what the person suffers from, so these names are removed before the illness is read.
_DIAG_SORTED = sorted(_DIAG_ALIASES, key=len, reverse=True)
_ILLNESS_PLACES = sorted((a for a in _ALL_ALIASES if any(d in a for d in _DIAG_ALIASES)), key=len, reverse=True)
_ILL_WORD = (r"(?:cancer|kidney|renal|heart|cardiac|cardiovascular|liver|burn|stroke|thalass?a?emia|dialysis|"
             r"ক্যান্সার|ক্যানসার|কিডনি|হার্ট|হৃদরোগ|লিভার|বার্ন|স্ট্রোক|থ্যালাসেমিয়া|ডায়ালাইসিস)")
_IN_NAME = (r"(?:[^\S\n]+(?:diseases?|research|urology|plastic|surgery|dialysis|general|specialised|specialized|medical|college|and|&|of|"
            r"রোগ|গবেষণা|ইউরোলজি|ডায়ালাইসিস|প্লাস্টিক|সার্জারি|জেনারেল|মেডিকেল|কলেজ|ও|এবং))")
_PLACE_NAME = re.compile(  # names that are not in the list, or misread: "x cancer research and hospital", "institute of kidney x"
    rf"{_ILL_WORD}{_IN_NAME}{{0,5}}[^\S\n]+(?:hospital|institute|foundation|cent(?:er|re)|clinic|society|হাসপাতাল|ইনস্টিটিউট|ইন্সটিটিউট|ফাউন্ডেশন|সেন্টার|ক্লিনিক|সমিতি)"
    rf"|(?:institute[^\S\n]+(?:of|for)|(?:cent(?:er|re)|foundation|society)[^\S\n]+for|hospital[^\S\n]+of)[^\S\n]+(?:\w+[^\S\n]+){{0,2}}?{_ILL_WORD}{_IN_NAME}{{0,5}}")


def match_diagnosis(text: str) -> str | None:
    low = normalize(text).lower()
    for alias in _ILLNESS_PLACES:
        if alias in low:
            low = low.replace(alias, " ; ")
    low = _PLACE_NAME.sub(" ; ", low)
    for alias in _DIAG_SORTED:
        i = low.find(alias)
        # a short word must stand at the start of a word: "রিং" (ring, a stent) is also the end of "ইঞ্জিনিয়ারিং"
        while i > 0 and len(alias) <= 4 and (low[i - 1].isalnum() or "ঀ" <= low[i - 1] <= "৿"):
            i = low.find(alias, i + 1)
        if i >= 0:
            return _DIAG_ALIASES[alias]
    return None


# "আমার বাবা খুব অসুস্থ" (my father is very ill): the words after the relative are not always a name
_NOT_A_NAME = set("খুব খুবই অনেক ভীষণ অত্যন্ত গুরুতর অসুস্থ অসুস্থতায় হঠাৎ দীর্ঘদিন দীর্ঘ গত বর্তমানে এখন আজ একজন একটি হাসপাতালে "
                  "ক্যান্সারে ক্যানসারে কিডনি হার্ট হৃদরোগে লিভার স্ট্রোক মারাত্মক মারাত্মকভাবে মৃত্যুর ভর্তি আক্রান্ত".split())
_NOT_A_NAME_N = {normalize(w) for w in _NOT_A_NAME}


def extract_name(text: str) -> str | None:
    t = normalize(text)
    low = t.lower()
    for pat in _NAME_PATTERNS:
        m = pat.search(t)
        if m and m.group(1).split()[:1] and normalize(m.group(1)).split()[0] not in _NOT_A_NAME_N:
            start, end = m.span(1)
            for alias in _HOSP_ALIASES:  # "Rakib Hossain Square Hospital e vorti" -> cut at the hospital
                if len(alias) >= 4:
                    pos = low.find(alias, start, end + len(alias))
                    if start < pos < end:
                        end = pos
            return t[start:end].strip(" .") or None
    return None


def extract_fields(text: str, payment_number: str | None = None) -> ExtractedFields:
    t = normalize(text)
    phones = [payment_number] if payment_number else find_phones(t)
    date = _DATE_RE.search(t)
    name, hospital = extract_name(t), match_hospital(t)
    if name is None or hospital is None:  # rules first; NER fills gaps in free-form Bangla text
        from ..nlp import ner

        ents = ner.entities(t)
        if name is None:
            name = ner.person_name(ents)
        if hospital is None:
            for org in ner.hospital_names(ents):
                hospital = match_hospital(org) or org
                break
    return ExtractedFields(
        patient_name=name,
        hospital=hospital,
        amount_bdt=main_amount(text),  # raw: bill reconciliation needs original Bangla digits + lines
        diagnosis=match_diagnosis(t),
        date=date.group(1) if date else None,
        phone_hmac=hmac_id(phones[0]) if phones else None,
    )
