"""Bangla/Banglish text normalization and money parsing."""
from __future__ import annotations

import re
import unicodedata

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# multiplier words (Bangla, Banglish, English)
_MULT = {
    "লাখ": 1e5, "লক্ষ": 1e5, "lakh": 1e5, "lac": 1e5, "lakhs": 1e5, "lacs": 1e5,
    "কোটি": 1e7, "crore": 1e7, "koti": 1e7,
    "হাজার": 1e3, "hajar": 1e3, "thousand": 1e3, "k": 1e3,
}
_CURRENCY = r"(?:bdt|tk\.?|taka|টাকা|৳)"
_NUM = r"\d[\d,]*(?:\.\d+)?"
_MULT_RE = "|".join(sorted(map(re.escape, _MULT), key=len, reverse=True))

_AMOUNT_PATTERNS = [
    # "BDT 4,00,000" / "৳ 250000" / "tk 2.5 lakh"
    re.compile(rf"{_CURRENCY}\s*[:\-]?\s*({_NUM})\s*({_MULT_RE})?(?![a-z])", re.IGNORECASE),
    # "4,00,000 taka" / "২.৫ লাখ টাকা" / "3 lakh"
    re.compile(rf"({_NUM})\s*({_MULT_RE})?\s*{_CURRENCY}", re.IGNORECASE),
    re.compile(rf"({_NUM})\s*({_MULT_RE})(?![a-z])", re.IGNORECASE),
]


def normalize(text: str) -> str:
    """NFC-normalize, convert Bangla digits, collapse spaces/tabs. KEEPS line breaks:
    documents are line-structured (letterhead, item lines, total line) and extraction relies on it."""
    text = unicodedata.normalize("NFC", text or "")
    text = text.translate(BN_DIGITS)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" ?\n[ \n]*", "\n", text)
    return text.strip()


def _to_float(num: str, mult: str | None) -> float | None:
    try:
        val = float(num.replace(",", ""))
    except ValueError:
        return None
    if mult:
        val *= _MULT[mult.lower()] if mult.lower() in _MULT else _MULT.get(mult, 1)
    return val


def parse_amounts(text: str) -> list[float]:
    """Return all BDT amounts mentioned, in order of appearance (deduplicated)."""
    t = normalize(text)
    found: list[tuple[int, float]] = []
    spans: list[tuple[int, int]] = []
    for pat in _AMOUNT_PATTERNS:
        for m in pat.finditer(t):
            if any(s <= m.start() < e for s, e in spans):
                continue
            val = _to_float(m.group(1), m.group(2))
            if val and val >= 100:  # ignore tiny numbers (ages, bed numbers)
                found.append((m.start(), val))
                spans.append(m.span())
    out: list[float] = []
    for _, v in sorted(found):
        if v not in out:
            out.append(v)
    return out


# ---------- OCR-robust amounts on bills / cost estimates ----------
# a space between digit groups = a comma lost by OCR on blurry images ("৩ ৩৮ ০০০" for "৩,৩৮,০০০")
_TOK = re.compile(r"[0-9০-৯](?:[0-9০-৯oO,\[\]|]| (?=[0-9০-৯]))*[0-9০-৯oO]|[0-9০-৯]")
_GROUPED = re.compile(r"\d{1,3}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+")
_MONEY_LINE = re.compile(r"টাকা|\btk\b|taka|bdt|৳", re.IGNORECASE)
PHONE_RE = re.compile(r"(?:\+?88)?0?1[3-9]\d{8}")
_TOTAL_LINE = re.compile(r"total|grand total|net payable|সর্বমোট|মোট", re.IGNORECASE)


def amount_variants(tok: str) -> list[int]:
    """Readings of an OCR'd amount whose lakh-grouping commas may have been misread as a digit.

    OCR reads the Bangla comma in "৮,২৫,০০০" as ০ or 7 -> "৮০২৫০০০০". Commas sit at fixed
    positions in Indian/BD grouping (x,xx,xx,xxx), so we try removing those positions right-to-left.
    """
    s = tok.translate(BN_DIGITS).replace("o", "0").replace("O", "0")
    if " " in s:
        joined = re.sub(r"[\[\]| ]", ",", s)
        # spaces only count as lost commas if the result is valid BD/Indian or Western grouping;
        # otherwise ("x8 2,000") the amount is the last chunk
        s = joined if _GROUPED.fullmatch(joined) else s.split()[-1]
    s = re.sub(r"[\[\]|]", ",", s)
    if "," in s:  # grouping survived: unambiguous
        digits = s.replace(",", "")
        return [int(digits)] if digits.isdigit() else []
    if not s.isdigit():
        return []
    out = [int(s)]
    cur = s
    for p in (len(s) - 4, len(s) - 7, len(s) - 10):
        if p <= 0 or s[p] not in "07":
            break
        cur = cur[:p] + cur[p + 1:]  # right-to-left removal keeps earlier indices valid
        out.append(int(cur))
    return out


def reconcile_bill(text: str) -> tuple[float | None, bool | None]:
    """(total, arithmetic_ok) for a bill/estimate with item lines + a total line.

    Picks the reading of each amount such that items sum to the total. arithmetic_ok is
    None when there is no total or too few items to check, False when no reading adds up.
    """
    items, totals = [], []
    for ln in (text or "").splitlines():
        if not _MONEY_LINE.search(ln):
            continue
        # phone numbers (bKash/Nagad) share lines with amounts in appeals; never read them as money
        toks = [t for t in _TOK.findall(ln) if not PHONE_RE.fullmatch(re.sub(r"[^0-9০-৯]", "", t).translate(BN_DIGITS))]
        if not toks:
            continue
        tok = max(toks, key=len)
        var = amount_variants(tok)
        if not var or max(var) < 100:
            continue
        bangla = bool(re.search(r"[০-৯]", tok))
        (totals if _TOTAL_LINE.search(ln) else items).append((var, bangla, "," in tok))
    if not totals:
        return None, None
    tvar, t_bn, t_comma = totals[-1]
    if 2 <= len(items) <= 6:
        from itertools import product
        for combo in product(*[v for v, _, _ in items]):
            if sum(combo) in tvar:
                return float(sum(combo)), True
    # no arithmetic proof: for Bangla digits without explicit commas, trust the fully re-grouped reading
    best = tvar[-1] if (t_bn and not t_comma) else tvar[0]
    return float(best), (False if len(items) >= 2 else None)


def main_amount(text: str) -> float | None:
    """The requested/total amount: bill arithmetic if available, else a 'total' line, else the largest amount."""
    total, _ = reconcile_bill(text)
    if total:
        return total
    t = normalize(text)
    m = re.search(r"(?:total|grand total|net payable|সর্বমোট|মোট)[^\n\d৳]{0,20}(.{0,40})", t, re.IGNORECASE)
    if m:
        amts = parse_amounts(m.group(1))
        if amts:
            return amts[0]
    amts = parse_amounts(t)
    return max(amts) if amts else None


def find_phones(text: str) -> list[str]:
    t = normalize(text).replace("-", "").replace(" ", "")
    return sorted({"0" + p[-10:] for p in PHONE_RE.findall(t)})


# ---------- contact details in stored text ----------
_D, _GAP = r"[0-9০-৯]", r"[\s\-.()]{0,2}"
_CONTACTS = re.compile("|".join([
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+",                                                             # e-mail address
    rf"(?<!{_D})(?:\+?{_GAP}[8৮]{_GAP}[8৮]{_GAP})?[0০]{_GAP}[1১]{_GAP}[3-9৩-৯](?:{_GAP}{_D}){{8}}(?!{_D})",  # mobile number, any spacing
    rf"(?<!{_D})\+?{_D}{{9,}}(?!{_D})",                                                              # bank account, NID, number without its zero
    rf"(?<!{_D}){_D}{{3,}}(?:-{_D}{{2,}}){{1,5}}(?!{_D})",                                             # groups joined by hyphens
    rf"(?:a/?c|acc(?:ount)?|nid|passport|হিসাব|একাউন্ট|অ্যাকাউন্ট|এনআইডি)[^\n\d০-৯]{{0,20}}{_D}(?:[\s\-]?{_D}){{5,}}",  # numbers named as such
]), re.IGNORECASE)


def mask_contacts(text: str) -> str:
    """The text without telephone, account, and ID numbers and e-mail addresses. Each one becomes "•".

    Case records keep the appeal text only to find re-posts. Amounts, dates, and ages stay readable.
    """
    def cover(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group().translate(BN_DIGITS))
        if "@" not in m.group() and re.fullmatch(r"(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])", digits):
            return m.group()  # a date such as 2026-12-26
        return "•" if "@" in m.group() or len(digits) >= 7 else m.group()

    return _CONTACTS.sub(cover, unicodedata.normalize("NFC", text or ""))
