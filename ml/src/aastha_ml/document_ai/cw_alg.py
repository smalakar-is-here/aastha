"""CW-ALG v3: Confusion-Weighted Adaptive Lexicon Gate + 3-Way Clinical OCR Selective Triage.

Features:
- Character confusion-weighted edit distance tailored to handwritten prescription glyphs.
- Platt-calibrated confidence combining raw OCR score and weighted lexicon similarity.
- OOV abstention guard preventing forced snapping of unknown/out-of-vocabulary medicines.
- 3-way clinical OCR selective triage: AUTO_ACCEPT_RX, PHARMACIST_REVIEW, REJECT_UNREADABLE.
- Built-in offline Bangladesh essential medicine lexicon + dynamic runtime lexicon loading.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from ..common.schemas import ClinicalOcrTriage, CwAlgCandidate, CwAlgResponse

# Built-in offline Bangladesh essential medicine lexicon (Brand -> Generic)
BD_ESSENTIAL_MEDICINES: dict[str, str] = {
    "Napa": "Paracetamol",
    "Napa Extra": "Paracetamol + Caffeine",
    "Napa Extend": "Paracetamol ER",
    "Seclo": "Omeprazole",
    "Sergel": "Esomeprazole",
    "Monas": "Montelukast",
    "Azithro": "Azithromycin",
    "Azithromycin": "Azithromycin",
    "Losectil": "Omeprazole",
    "Maxpro": "Esomeprazole",
    "Fexo": "Fexofenadine",
    "Telfast": "Fexofenadine",
    "Ace": "Paracetamol",
    "Alatrol": "Cetirizine",
    "Algin": "Tiemonium Methylsulphate",
    "Amdocal": "Amlodipine",
    "Azyth": "Azithromycin",
    "Baclon": "Baclofen",
    "Bislol": "Bisoprolol",
    "Calbo-D": "Calcium + Vitamin D3",
    "Cef-3": "Cefixime",
    "Ciprocin": "Ciprofloxacin",
    "Clonapex": "Clonazepam",
    "Comet": "Metformin",
    "Diclofen": "Diclofenac",
    "Ecosprin": "Aspirin",
    "Fimoxyl": "Amoxicillin",
    "Finix": "Rabeprazole",
    "Flugal": "Fluconazole",
    "Histacin": "Chlorpheniramine",
    "Klobid": "Clopidogrel",
    "Maxima": "Esomeprazole",
    "Methicap": "Mecobalamin",
    "Metro": "Metronidazole",
    "Montene": "Montelukast",
    "Naprox": "Naproxen",
    "Omep": "Omeprazole",
    "Pantonix": "Pantoprazole",
    "Provair": "Montelukast",
    "Renova": "Paracetamol",
    "Romycin": "Azithromycin",
    "Tryptin": "Amitriptyline",
    "Zimax": "Azithromycin",
}

# Visually confusable glyph groups in doctor handwriting OCR (reduced substitution cost)
_CONFUSION_GROUPS: tuple[str, ...] = (
    "li1tj",
    "o0ae",
    "nmrh",
    "ceo",
    "uvn",
    "gq9",
    "pqbd",
    "s5z",
    "ft",
    "xk",
)

_CONFUSION_COST = 0.35
_CONFUSION_PAIRS: set[tuple[str, str]] = set()
for _grp in _CONFUSION_GROUPS:
    for _i, _a in enumerate(_grp):
        for _b in _grp[_i + 1 :]:
            _CONFUSION_PAIRS.add((_a, _b))
            _CONFUSION_PAIRS.add((_b, _a))

_ALPHA_RE = re.compile(r"[A-Za-z]")


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def _sub_cost(c1: str, c2: str) -> float:
    a, b = c1.lower(), c2.lower()
    if a == b:
        return 0.0
    if (a, b) in _CONFUSION_PAIRS:
        return _CONFUSION_COST
    return 1.0


def confusion_weighted_distance(source: str, target: str) -> float:
    """Normalized confusion-weighted Levenshtein distance in [0.0, 1.0]."""
    s = source.strip().lower()
    t = target.strip().lower()
    if not s and not t:
        return 0.0
    if not s or not t:
        return 1.0
    m, n = len(s), len(t)
    prev = [float(j) for j in range(n + 1)]
    for i in range(1, m + 1):
        curr = [float(i)] + [0.0] * n
        si = s[i - 1]
        for j in range(1, n + 1):
            cost = _sub_cost(si, t[j - 1])
            curr[j] = min(
                prev[j] + 1.0,        # deletion
                curr[j - 1] + 1.0,    # insertion
                prev[j - 1] + cost,   # confusion-weighted substitution
            )
        prev = curr
    return min(1.0, prev[n] / max(m, n))


class ConfusionWeightedLexiconGate:
    """CW-ALG v3: confusion-weighted edit distance + Platt calibration + OOV abstention + 3-way triage."""

    ENGINE_NAME = "cw_alg_v3"

    def __init__(
        self,
        lexicon: Mapping[str, str | None] | Iterable[str] | None = None,
        *,
        oov_max_distance: float = 0.42,
        auto_accept_max_distance: float = 0.25,
        accept_threshold: float = 0.80,
        reject_threshold: float = 0.35,
        platt_ocr_weight: float = 3.20,
        platt_sim_weight: float = 4.00,
        platt_bias: float = -4.20,
    ) -> None:
        self.lexicon: dict[str, str | None] = dict(BD_ESSENTIAL_MEDICINES)
        if lexicon is not None:
            self.load_lexicon(lexicon)
        self.oov_max_distance = float(oov_max_distance)
        self.auto_accept_max_distance = float(auto_accept_max_distance)
        self.accept_threshold = float(accept_threshold)
        self.reject_threshold = float(reject_threshold)
        self.platt_ocr_weight = float(platt_ocr_weight)
        self.platt_sim_weight = float(platt_sim_weight)
        self.platt_bias = float(platt_bias)

    def load_lexicon(self, source: str | Path | Mapping[str, str | None] | Iterable[str]) -> int:
        """Dynamically merge brand terms from a JSON file, mapping, or iterable. Returns lexicon size."""
        if isinstance(source, (str, Path)):
            p = Path(source)
            data = json.loads(p.read_text(encoding="utf-8"))
            return self.load_lexicon(data)
        if isinstance(source, Mapping):
            for k, v in source.items():
                term = str(k).strip()
                if term:
                    self.lexicon[term] = str(v).strip() if v is not None else self.lexicon.get(term)
        else:
            for item in source:
                term = str(item).strip()
                if term and term not in self.lexicon:
                    self.lexicon[term] = None
        return len(self.lexicon)

    def platt_calibrate(self, ocr_confidence: float, lexicon_similarity: float) -> float:
        """Platt-calibrated probability combining raw OCR confidence and lexicon similarity."""
        c = max(0.0, min(1.0, float(ocr_confidence)))
        s = max(0.0, min(1.0, float(lexicon_similarity)))
        z = self.platt_ocr_weight * c + self.platt_sim_weight * s + self.platt_bias
        return round(_sigmoid(z), 4)

    @staticmethod
    def _is_unreadable_text(raw_text: str) -> bool:
        cleaned = raw_text.strip()
        if len(cleaned) < 2:
            return True
        alpha_count = len(_ALPHA_RE.findall(cleaned))
        return (alpha_count / len(cleaned)) < 0.40

    def evaluate(
        self,
        raw_text: str,
        ocr_confidence: float = 0.75,
        *,
        extra_lexicon: Iterable[str] | None = None,
        top_k: int = 3,
    ) -> CwAlgResponse:
        """Run CW-ALG v3 lexicon gating, OOV abstention, Platt calibration, and 3-way clinical triage."""
        cleaned = (raw_text or "").strip()
        ocr_conf = max(0.0, min(1.0, float(ocr_confidence)))

        if self._is_unreadable_text(cleaned):
            cal = self.platt_calibrate(ocr_conf * 0.5, 0.0)
            return CwAlgResponse(
                raw_text=raw_text,
                resolved_text=None,
                generic_name=None,
                calibrated_confidence=cal,
                oov_abstained=True,
                triage_decision=ClinicalOcrTriage.REJECT_UNREADABLE,
                weighted_edit_distance=1.0,
                candidates=[],
            )

        active_lex: dict[str, str | None] = dict(self.lexicon)
        if extra_lexicon:
            for term in extra_lexicon:
                t = str(term).strip()
                if t and t not in active_lex:
                    active_lex[t] = None

        scored: list[CwAlgCandidate] = []
        for term, generic in active_lex.items():
            dist = confusion_weighted_distance(cleaned, term)
            scored.append(
                CwAlgCandidate(
                    term=term,
                    generic=generic,
                    weighted_distance=round(dist, 4),
                    similarity=round(1.0 - dist, 4),
                )
            )
        scored.sort(key=lambda c: (c.weighted_distance, len(c.term)))
        top_candidates = scored[: max(1, top_k)]
        best = top_candidates[0]

        cal_conf = self.platt_calibrate(ocr_conf, best.similarity)
        oov_abstained = best.weighted_distance > self.oov_max_distance

        if cal_conf < self.reject_threshold or (ocr_conf < 0.25 and best.weighted_distance > 0.35):
            triage = ClinicalOcrTriage.REJECT_UNREADABLE
            resolved_text = None
            generic_name = None
            oov_abstained = True
        elif oov_abstained:
            # Readable token not in lexicon: abstain from forced snapping and escalate to pharmacist
            triage = ClinicalOcrTriage.PHARMACIST_REVIEW
            resolved_text = None
            generic_name = None
        elif cal_conf >= self.accept_threshold and best.weighted_distance <= self.auto_accept_max_distance:
            triage = ClinicalOcrTriage.AUTO_ACCEPT_RX
            resolved_text = best.term
            generic_name = best.generic
        else:
            triage = ClinicalOcrTriage.PHARMACIST_REVIEW
            resolved_text = best.term
            generic_name = best.generic

        return CwAlgResponse(
            raw_text=raw_text,
            resolved_text=resolved_text,
            generic_name=generic_name,
            calibrated_confidence=cal_conf,
            oov_abstained=oov_abstained,
            triage_decision=triage,
            weighted_edit_distance=best.weighted_distance,
            candidates=top_candidates,
        )


__all__ = [
    "BD_ESSENTIAL_MEDICINES",
    "ConfusionWeightedLexiconGate",
    "confusion_weighted_distance",
]
