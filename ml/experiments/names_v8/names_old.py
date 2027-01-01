"""Cross-script person-name similarity (Bangla <-> English/Banglish).

"নুসরাত হোসেন" vs "Nusrat Hossain": romanize Bangla, then compare consonant skeletons
(vowels and doubled letters vary a lot between spellings; consonants are stable).
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz

_BN2LAT = {
    "অ": "o", "আ": "a", "ই": "i", "ঈ": "i", "উ": "u", "ঊ": "u", "ঋ": "ri", "এ": "e", "ঐ": "oi", "ও": "o", "ঔ": "ou",
    "া": "a", "ি": "i", "ী": "i", "ু": "u", "ূ": "u", "ৃ": "ri", "ে": "e", "ৈ": "oi", "ো": "o", "ৌ": "ou",
    "ক": "k", "খ": "kh", "গ": "g", "ঘ": "gh", "ঙ": "ng", "চ": "ch", "ছ": "ch", "জ": "j", "ঝ": "jh", "ঞ": "n",
    "ট": "t", "ঠ": "th", "ড": "d", "ঢ": "dh", "ণ": "n", "ত": "t", "থ": "th", "দ": "d", "ধ": "dh", "ন": "n",
    "প": "p", "ফ": "f", "ব": "b", "ভ": "bh", "ম": "m", "য": "j", "র": "r", "ল": "l", "শ": "sh", "ষ": "sh",
    "স": "s", "হ": "h", "ড়": "r", "ঢ়": "rh", "য়": "y", "ৎ": "t", "ং": "ng", "ঃ": "", "ঁ": "", "্": "", "়": "",
}
# English spellings that map to the same Bangla sounds
_LAT_EQ = [("ph", "f"), ("sh", "s"), ("ch", "c"), ("kh", "k"), ("gh", "g"), ("th", "t"), ("dh", "d"), ("bh", "b"),
           ("z", "j"), ("q", "k"), ("w", "o"), ("v", "b"), ("x", "ks"), ("y", "i"), ("c", "k")]
_TITLES = re.compile(r"\b(md|mohd|mst|mrs|mr|ms|dr|late|baby)\b\.?", re.I)


def romanize(name: str) -> str:
    out = "".join(_BN2LAT.get(ch, ch) for ch in name)
    return out.lower()


def skeleton(name: str) -> str:
    s = _TITLES.sub(" ", romanize(name))
    s = re.sub(r"[^a-z ]", "", s)
    for a, b in _LAT_EQ:
        s = s.replace(a, b)
    s = re.sub(r"[aeiou]", "", s)           # drop vowels
    s = re.sub(r"(.)\1+", r"\1", s)          # collapse doubles: hossain -> hsn
    return " ".join(w for w in s.split() if w)


def name_similarity(a: str | None, b: str | None) -> float:
    """0..1. Works within and across scripts."""
    if not a or not b:
        return 0.0
    direct = fuzz.token_sort_ratio(romanize(a), romanize(b)) / 100
    skel = fuzz.token_sort_ratio(skeleton(a), skeleton(b)) / 100
    return max(direct, skel)
