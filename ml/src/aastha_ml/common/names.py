"""Cross-script person-name similarity (Bangla <-> English/Banglish).

"মোঃ সুমাইয়া রায়" vs "Sumaiya Roy": titles are removed, Bangla is written with Latin letters, and the names are compared word
by word. Within a word the consonants decide, because vowels vary a lot between spellings. The order of the words, initials,
and a missing "Md." do not matter.

The result supports two decisions of the service: below 0.75 the names contradict each other, from 0.8 they name the same
person. A name that is only a part of the other one ("Sumaiya" for "Sumaiya Roy") contradicts nothing and proves nothing, so
it gets at most 0.78.

Checked on 7,402 real English-Bangla name pairs from Wikidata (ml/experiments/names_v8). Of the 3,786 pairs held back for the
test, 0.9% fall below 0.75; with the earlier version it was 4.1%.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from rapidfuzz import fuzz

PART = 0.78  # a name that is a part of the other one

_BN2LAT = {
    "অ": "o", "আ": "a", "ই": "i", "ঈ": "i", "উ": "u", "ঊ": "u", "ঋ": "ri", "এ": "e", "ঐ": "oi", "ও": "o", "ঔ": "ou",
    "া": "a", "ি": "i", "ী": "i", "ু": "u", "ূ": "u", "ৃ": "ri", "ে": "e", "ৈ": "oi", "ো": "o", "ৌ": "ou",
    "ক": "k", "খ": "kh", "গ": "g", "ঘ": "gh", "ঙ": "ng", "চ": "ch", "ছ": "ch", "জ": "j", "ঝ": "jh", "ঞ": "n",
    "ট": "t", "ঠ": "th", "ড": "d", "ঢ": "dh", "ণ": "n", "ত": "t", "থ": "th", "দ": "d", "ধ": "dh", "ন": "n",
    "প": "p", "ফ": "f", "ব": "b", "ভ": "bh", "ম": "m", "য": "j", "র": "r", "ল": "l", "শ": "sh", "ষ": "sh",
    "স": "s", "হ": "h", "ৎ": "t", "ং": "ng", "ঃ": "", "ঁ": "", "্": "", "়": "",
}
# letters that NFC writes with a separate dot, and the second letter of some consonant clusters
_BN_PAIRS = [("ড়", "r"), ("ঢ়", "rh"), ("য়", "y"), ("্য", "y"), ("্ব", "w")]
_BN_PAIRS = [(unicodedata.normalize("NFD", a), b) for a, b in _BN_PAIRS]
# English spellings that map to the same Bangla sounds
_LAT_EQ = [("ph", "f"), ("sh", "s"), ("ch", "c"), ("kh", "k"), ("gh", "g"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("jh", "j"),
           ("z", "j"), ("q", "k"), ("w", "o"), ("v", "b"), ("x", "ks"), ("y", "i"), ("c", "k")]
# written before a name; "Md." and "Mohammad" are left out in many documents and posts
_TITLES = {"md", "mohd", "mst", "mosammat", "mrs", "mr", "ms", "miss", "dr", "prof", "late", "baby", "mohammad", "mohammed", "muhammad",
           "muhammed", "mohamed", "mohammod", "mohamad", "hazi", "haji", "alhaj",
           "মো", "মোঃ", "মোহাং", "মোছাঃ", "মোছা", "মোসাঃ", "মোসা", "মোসাম্মৎ", "মোছাম্মৎ", "মিস", "মিসেস", "মিঃ", "মি", "জনাব", "জনাবা", "বেবি",
           "ডাঃ", "ডা", "ডঃ", "ড", "ডক্টর", "অধ্যাপক", "মৃত", "মরহুম", "মরহুমা", "হাজী", "হাজি", "আলহাজ্ব", "আলহাজ", "শ্রী", "শ্রীমতী",
           "মোহাম্মদ", "মুহাম্মদ", "মোহাম্মাদ", "মুহাম্মাদ", "মোহাম্মেদ"}
_TITLES = {unicodedata.normalize("NFC", t) for t in _TITLES}


# initials written out in Bangla: "এ কে এম" = "A. K. M."
_INITIALS = {"এ": "a", "বি": "b", "সি": "c", "ডি": "d", "ই": "e", "এফ": "f", "জি": "g", "এইচ": "h", "আই": "i", "জে": "j", "কে": "k", "এল": "l", "এম": "m",
             "এন": "n", "ও": "o", "পি": "p", "কিউ": "q", "আর": "r", "এস": "s", "টি": "t", "ইউ": "u", "ভি": "v", "জেড": "z"}


def romanize(name: str) -> str:
    s = unicodedata.normalize("NFD", name)
    for a, b in _BN_PAIRS:
        s = s.replace(a, b)
    return "".join(_BN2LAT.get(ch, ch) for ch in s).lower()


def words(name: str) -> list[str]:
    """The words of a name without titles, still in their own script. Initials become single Latin letters."""
    raw = [x for x in re.split(r"[^\w\u0980-\u09ff]+", unicodedata.normalize("NFC", name)) if x and not x.isdigit()]
    w = [x for x in raw if x.lower() not in _TITLES] or raw
    mixed = any(x != x.upper() for x in w)
    out = []
    for x in w:
        if len(w) > 1 and x in _INITIALS:
            out.append(_INITIALS[x])
        elif mixed and len(x) <= 4 and x.isascii() and x.isupper():  # "AKM Rahman"
            out += list(x.lower())
        else:
            out.append(x)
    return out


def _consonants(word: str) -> str:
    s = re.sub(r"[^a-z]", "", romanize(word))
    s = re.sub(r"(?<=[aeiouy])h$", "", s)  # Miah = Mia, Shah = Sha
    for a, b in _LAT_EQ:
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiou]", "", s))


def skeleton(name: str) -> str:
    """Consonants of every word, used to find candidate cases with a similar name."""
    return " ".join(k for k in map(_consonants, words(name)) if k)


def _plain(word: str) -> str:
    s = re.sub(r"[^a-z]", "", romanize(word))
    for a, b in _LAT_EQ:
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s)


# chosen on real English-Bangla name pairs (ml/experiments/names_v8)
W_SOUND, LOW, HIGH, WORST = 0.7, 0.4, 0.9, 0.0


@lru_cache(maxsize=100_000)
def _word_similarity(a: str, b: str) -> float:
    """0: different words, 1: the same word in another spelling."""
    pa, pb = _plain(a), _plain(b)
    if not pa or not pb:
        return 0.0
    if pa == pb:
        return 1.0
    ka, kb = _consonants(a), _consonants(b)
    if min(len(a), len(b)) == 1:  # an initial
        return 0.9 if pa[0] == pb[0] or (ka and ka[:1] == kb[:1]) else 0.0
    letters, sound = fuzz.ratio(pa, pb) / 100, fuzz.ratio(ka, kb) / 100 if ka and kb else 0.0
    s = max(letters, W_SOUND * sound + (1 - W_SOUND) * letters)
    return min(1.0, max(0.0, (s - LOW) / (HIGH - LOW)))


def name_similarity(a: str | None, b: str | None) -> float:
    """0..1. Works within and across scripts."""
    if not a or not b:
        return 0.0
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return 0.0
    if len(wa) > len(wb):
        wa, wb = wb, wa
    # every word of the shorter name gets the best free word of the longer one
    pairs = sorted(((_word_similarity(x, y), -abs(i - j), i, j) for i, x in enumerate(wa) for j, y in enumerate(wb)), reverse=True)
    used_a, used_b, total, weight, worst, full = set(), set(), 0.0, 0.0, 1.0, 0
    for s, _, i, j in pairs:
        if i in used_a or j in used_b:
            continue
        used_a.add(i), used_b.add(j)
        n = max(len(_consonants(wa[i])), len(_consonants(wb[j])), 1) ** 0.5
        total, weight, worst = total + s * n, weight + n, min(worst, s)
        full += min(len(wa[i]), len(wb[j])) > 1
    score = (1 - WORST) * total / weight + WORST * worst
    if len(wa) < len(wb) and full < 2:  # one word, perhaps with an initial, against a longer name
        score = min(score, PART)
    if len(wa) != len(wb):  # "Abdur Rahim" = "Abdurrahim"
        joined = _word_similarity("".join(wa), "".join(wb))
        score = max(score, joined if joined >= 0.95 else 0.0)
    return score
