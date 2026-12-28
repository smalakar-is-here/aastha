"""CW-ALG v3 Clinical Prescription Dosage Parser & Plausibility Guard (Bangladesh Rx).

Upgrades CW-ALG v3 with:
- `RxDosageParser`: Parses Bangladesh clinical prescription lines (`1+0+1`, `1+1+1`,
  `0+0+1`, `500mg`, `20mg`, `7 days`, `BD`, `TDS`, `OD`, etc.) into structured
  `ParsedPrescriptionLine` dataclasses.
- `ClinicalPlausibilityGuard`: Maps resolved medicines to therapeutic classes
  (PPIs, Analgesics, Antibiotics, Antihistamines, etc.), detects duplicate same-class
  therapy (a strong fraud-template signal in copy-paste fundraising prescriptions)
  and implausible dosages (e.g. `Napa 5000mg`), and returns a bounded
  `clinical_anomaly_score` in `[0.0, 1.0]`.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from .cw_alg import BD_ESSENTIAL_MEDICINES, ConfusionWeightedLexiconGate

# Canonical therapeutic class -> Bangladesh brand names & generic aliases
THERAPEUTIC_CLASSES: dict[str, tuple[str, ...]] = {
    "PPI": (
        "Seclo",
        "Sergel",
        "Maxpro",
        "Losectil",
        "Omep",
        "Pantonix",
        "Finix",
        "Maxima",
        "Omeprazole",
        "Esomeprazole",
        "Pantoprazole",
        "Rabeprazole",
    ),
    "ANALGESIC": (
        "Napa",
        "Napa Extra",
        "Napa Extend",
        "Ace",
        "Renova",
        "Naprox",
        "Diclofen",
        "Paracetamol",
        "Paracetamol + Caffeine",
        "Paracetamol ER",
        "Naproxen",
        "Diclofenac",
    ),
    "ANTIBIOTIC": (
        "Azithro",
        "Azithromycin",
        "Azyth",
        "Romycin",
        "Zimax",
        "Cef-3",
        "Cefixime",
        "Ciprocin",
        "Ciprofloxacin",
        "Fimoxyl",
        "Amoxicillin",
        "Metro",
        "Metronidazole",
    ),
    "ANTIHISTAMINE": (
        "Fexo",
        "Telfast",
        "Fexofenadine",
        "Alatrol",
        "Cetirizine",
        "Histacin",
        "Chlorpheniramine",
    ),
    "LEUKOTRIENE_ANTAGONIST": (
        "Monas",
        "Montene",
        "Provair",
        "Montelukast",
    ),
}

# Lowercase lookup: brand/generic -> therapeutic class
MEDICINE_TO_CLASS: dict[str, str] = {
    name.lower(): cls_name
    for cls_name, names in THERAPEUTIC_CLASSES.items()
    for name in names
}

# Canonical case lookup: lowercase -> canonical display name
_CANONICAL_NAME_LOOKUP: dict[str, str] = {
    name.lower(): name
    for names in THERAPEUTIC_CLASSES.values()
    for name in names
}
for _brand in BD_ESSENTIAL_MEDICINES:
    _CANONICAL_NAME_LOOKUP.setdefault(_brand.lower(), _brand)

# Safe clinical dosage bounds: (min_unit_mg, max_unit_mg, max_daily_mg)
DOSAGE_BOUNDS_MG: dict[str, tuple[float, float, float]] = {
    # Analgesics
    "napa": (80.0, 1000.0, 4000.0),
    "napa extra": (250.0, 1000.0, 4000.0),
    "napa extend": (500.0, 1000.0, 4000.0),
    "ace": (80.0, 1000.0, 4000.0),
    "renova": (80.0, 1000.0, 4000.0),
    "paracetamol": (80.0, 1000.0, 4000.0),
    "naprox": (250.0, 550.0, 1500.0),
    "diclofen": (25.0, 100.0, 150.0),
    # PPIs
    "seclo": (10.0, 40.0, 80.0),
    "sergel": (10.0, 40.0, 80.0),
    "maxpro": (10.0, 40.0, 80.0),
    "losectil": (10.0, 40.0, 80.0),
    "omep": (10.0, 40.0, 80.0),
    "pantonix": (20.0, 40.0, 80.0),
    "finix": (10.0, 20.0, 40.0),
    "maxima": (20.0, 40.0, 80.0),
    "omeprazole": (10.0, 40.0, 80.0),
    "esomeprazole": (10.0, 40.0, 80.0),
    # Antibiotics
    "azithro": (100.0, 1000.0, 1000.0),
    "azithromycin": (100.0, 1000.0, 1000.0),
    "azyth": (100.0, 1000.0, 1000.0),
    "romycin": (100.0, 1000.0, 1000.0),
    "zimax": (100.0, 1000.0, 1000.0),
    "cef-3": (100.0, 400.0, 800.0),
    "cefixime": (100.0, 400.0, 800.0),
    "ciprocin": (250.0, 750.0, 1500.0),
    "fimoxyl": (125.0, 1000.0, 3000.0),
    "metro": (200.0, 800.0, 2400.0),
    # Antihistamines
    "fexo": (30.0, 180.0, 360.0),
    "telfast": (30.0, 180.0, 360.0),
    "fexofenadine": (30.0, 180.0, 360.0),
    "alatrol": (2.5, 20.0, 20.0),
    "cetirizine": (2.5, 20.0, 20.0),
    "histacin": (2.0, 8.0, 24.0),
    "chlorpheniramine": (2.0, 8.0, 24.0),
    # Leukotriene antagonists
    "monas": (4.0, 10.0, 10.0),
    "montene": (4.0, 10.0, 10.0),
    "provair": (4.0, 10.0, 10.0),
}

_CLASS_FALLBACK_BOUNDS_MG: dict[str, tuple[float, float, float]] = {
    "PPI": (10.0, 80.0, 160.0),
    "ANALGESIC": (25.0, 1000.0, 4000.0),
    "ANTIBIOTIC": (100.0, 1000.0, 3000.0),
    "ANTIHISTAMINE": (2.0, 180.0, 360.0),
    "LEUKOTRIENE_ANTAGONIST": (4.0, 10.0, 10.0),
}

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Latin frequency code -> (canonical_code, canonical_schedule, daily_doses)
_FREQ_MAP: dict[str, tuple[str, str | None, float | None]] = {
    "OD": ("OD", "1+0+0", 1.0),
    "QD": ("OD", "1+0+0", 1.0),
    "HS": ("HS", "0+0+1", 1.0),
    "ON": ("HS", "0+0+1", 1.0),
    "BD": ("BD", "1+0+1", 2.0),
    "BID": ("BD", "1+0+1", 2.0),
    "TDS": ("TDS", "1+1+1", 3.0),
    "TID": ("TDS", "1+1+1", 3.0),
    "QDS": ("QDS", "1+1+1+1", 4.0),
    "QID": ("QDS", "1+1+1+1", 4.0),
    "SOS": ("SOS", None, None),
    "PRN": ("SOS", None, None),
}

# Patterns for Bangladesh prescription tokens
_PREFIX_NOISE_RE = re.compile(r"^\s*(?:rx\.?|\d+[\.\)\-]|[\-\*•])\s*", re.IGNORECASE)
_DOSAGE_FORM_RE = re.compile(
    r"\b(Tab(?:let)?|Cap(?:sule)?|Syp|Syrup|Susp(?:ension)?|Inj(?:ection)?|Drop(?:s)?|Oint(?:ment)?|Cream|Gel)\.?\b",
    re.IGNORECASE,
)
_STRENGTH_RE = re.compile(
    r"(?<!\w)(\d+(?:\.\d+)?)\s*(mg|mcg|ug|g|gm)\b",
    re.IGNORECASE,
)
_SCHEDULE_RE = re.compile(
    r"(?<!\w)(\d+(?:\.\d+)?|1/2)\s*\+\s*(\d+(?:\.\d+)?|1/2)\s*\+\s*(\d+(?:\.\d+)?|1/2)(?:\s*\+\s*(\d+(?:\.\d+)?|1/2))?(?!\w)"
)
_FREQ_RE = re.compile(
    r"\b(OD|QD|BD|BID|TDS|TID|QDS|QID|HS|ON|SOS|PRN)\b",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(
    r"(?:(?:for|x|×)\s*)?(\d+)\s*(days?|day|d|weeks?|wks?|wk|w|months?|mos?|mo|দিন|সপ্তাহ|মাস)\b",
    re.IGNORECASE,
)
_TRAILING_NOTES_RE = re.compile(
    r"\b(before\s+meal|after\s+meal|with\s+meal|ac|pc|stat|continue|cont\.?|daily|x|for)\b",
    re.IGNORECASE,
)


def _parse_slot_value(token: str) -> float:
    if token == "1/2":
        return 0.5
    return float(token)


def _format_slot_value(val: float) -> str:
    return str(int(val)) if val.is_integer() else f"{val:g}"


def _infer_freq_from_slots(slots: tuple[float, ...], daily_doses: float) -> str | None:
    if len(slots) == 3 and slots == (0.0, 0.0, 1.0):
        return "OD"
    if abs(daily_doses - 1.0) < 1e-6:
        return "OD"
    if abs(daily_doses - 2.0) < 1e-6:
        return "BD"
    if abs(daily_doses - 3.0) < 1e-6:
        return "TDS"
    if abs(daily_doses - 4.0) < 1e-6:
        return "QDS"
    return None


@dataclass(frozen=True)
class ParsedPrescriptionLine:
    """Structured representation of a single Bangladesh prescription line."""

    raw_line: str
    medicine_name: str | None
    dosage_form: str | None = None
    strength_mg: float | None = None
    strength_text: str | None = None
    schedule: str | None = None
    frequency_code: str | None = None
    daily_doses: float | None = None
    daily_dose_mg: float | None = None
    duration_days: int | None = None
    resolved_brand: str | None = None
    generic_name: str | None = None
    therapeutic_class: str | None = None


@dataclass(frozen=True)
class ClinicalAnomaly:
    """Single clinical plausibility or fraud-template anomaly finding."""

    code: str
    severity: float
    therapeutic_class: str | None = None
    medicines: tuple[str, ...] = ()
    detail: str = ""


@dataclass
class ClinicalPlausibilityReport:
    """Aggregated prescription plausibility audit and anomaly score in [0.0, 1.0]."""

    parsed_lines: list[ParsedPrescriptionLine] = field(default_factory=list)
    anomalies: list[ClinicalAnomaly] = field(default_factory=list)
    clinical_anomaly_score: float = 0.0
    is_plausible: bool = True
    class_counts: dict[str, int] = field(default_factory=dict)
    duplicate_classes: dict[str, list[str]] = field(default_factory=dict)


class RxDosageParser:
    """Structured parser for Bangladesh clinical prescription strings."""

    def parse_line(self, raw_line: str) -> ParsedPrescriptionLine:
        """Parse a single prescription line into a `ParsedPrescriptionLine`."""
        original = raw_line or ""
        text = original.translate(_BANGLA_DIGITS).strip()
        if not text:
            return ParsedPrescriptionLine(raw_line=original, medicine_name=None)

        working = _PREFIX_NOISE_RE.sub("", text)

        # 1. Dosage form (Tab., Cap., Syp., Inj., etc.)
        dosage_form: str | None = None
        form_match = _DOSAGE_FORM_RE.search(working)
        if form_match:
            dosage_form = form_match.group(1).capitalize()
            working = working[: form_match.start()] + " " + working[form_match.end() :]

        # 2. Strength (500mg, 20mg, 1g, 250mcg)
        strength_mg: float | None = None
        strength_text: str | None = None
        str_match = _STRENGTH_RE.search(working)
        if str_match:
            val = float(str_match.group(1))
            unit = str_match.group(2).lower()
            if unit in ("g", "gm"):
                strength_mg = round(val * 1000.0, 4)
            elif unit in ("mcg", "ug"):
                strength_mg = round(val / 1000.0, 4)
            else:
                strength_mg = round(val, 4)
            strength_text = f"{str_match.group(1)}{unit}"
            working = working[: str_match.start()] + " " + working[str_match.end() :]

        # 3. Bangladesh morning+noon+night schedule (1+0+1, 1+1+1, 0+0+1, etc.)
        schedule: str | None = None
        daily_doses: float | None = None
        freq_code: str | None = None
        sched_match = _SCHEDULE_RE.search(working)
        if sched_match:
            raw_slots = [s for s in sched_match.groups() if s is not None]
            slots = tuple(_parse_slot_value(s) for s in raw_slots)
            schedule = "+".join(_format_slot_value(v) for v in slots)
            daily_doses = round(sum(slots), 4)
            freq_code = _infer_freq_from_slots(slots, daily_doses)
            working = working[: sched_match.start()] + " " + working[sched_match.end() :]

        # 4. Latin frequency abbreviation (OD, BD, TDS, QDS, HS, SOS)
        freq_match = _FREQ_RE.search(working)
        if freq_match:
            canonical_code, mapped_sched, mapped_doses = _FREQ_MAP[freq_match.group(1).upper()]
            freq_code = canonical_code
            if schedule is None and mapped_sched is not None:
                schedule = mapped_sched
            if daily_doses is None and mapped_doses is not None:
                daily_doses = mapped_doses
            working = working[: freq_match.start()] + " " + working[freq_match.end() :]

        # 5. Duration (7 days, 2 weeks, 1 month, 7d)
        duration_days: int | None = None
        dur_match = _DURATION_RE.search(working)
        if dur_match:
            count = int(dur_match.group(1))
            unit = dur_match.group(2).lower()
            if unit.startswith(("w", "সপ্তাহ")):
                duration_days = count * 7
            elif unit.startswith(("m", "মাস")):
                duration_days = count * 30
            else:
                duration_days = count
            working = working[: dur_match.start()] + " " + working[dur_match.end() :]

        # 6. Clean remaining tokens to extract medicine name
        working = _TRAILING_NOTES_RE.sub(" ", working)
        working = re.sub(r"[,;:|/()\[\]]+", " ", working)
        working = re.sub(r"\s+-\s+|\s+-\s*$|^-\s*", " ", working)
        working = re.sub(r"\s+", " ", working).strip(" .-+")
        medicine_name = working if working else None

        daily_dose_mg = (
            round(strength_mg * daily_doses, 4)
            if (strength_mg is not None and daily_doses is not None)
            else None
        )

        return ParsedPrescriptionLine(
            raw_line=original,
            medicine_name=medicine_name,
            dosage_form=dosage_form,
            strength_mg=strength_mg,
            strength_text=strength_text,
            schedule=schedule,
            frequency_code=freq_code,
            daily_doses=daily_doses,
            daily_dose_mg=daily_dose_mg,
            duration_days=duration_days,
        )

    def parse_prescription(self, prescription: str | Iterable[str]) -> list[ParsedPrescriptionLine]:
        """Parse a multi-line prescription block or iterable of line strings."""
        if isinstance(prescription, str):
            raw_lines = [ln.strip() for ln in re.split(r"[\r\n]+", prescription) if ln.strip()]
        else:
            raw_lines = [str(ln).strip() for ln in prescription if str(ln).strip()]
        return [self.parse_line(line) for line in raw_lines]


class ClinicalPlausibilityGuard:
    """Checks resolved Bangladesh prescriptions for duplicate-therapy and dosage anomalies."""

    ENGINE_NAME = "cw_alg_v3_clinical_guard"

    def __init__(
        self,
        *,
        parser: RxDosageParser | None = None,
        lexicon_gate: ConfusionWeightedLexiconGate | None = None,
        extra_class_map: Mapping[str, str] | None = None,
        plausibility_threshold: float = 0.40,
        use_cw_alg_resolution: bool = True,
    ) -> None:
        self.parser = parser or RxDosageParser()
        self.lexicon_gate = lexicon_gate or ConfusionWeightedLexiconGate()
        self.class_map: dict[str, str] = dict(MEDICINE_TO_CLASS)
        if extra_class_map:
            for med, cls_name in extra_class_map.items():
                self.class_map[med.strip().lower()] = cls_name.strip().upper()
        self.plausibility_threshold = float(plausibility_threshold)
        self.use_cw_alg_resolution = bool(use_cw_alg_resolution)

    def _resolve_line(self, line: ParsedPrescriptionLine) -> ParsedPrescriptionLine:
        """Resolve brand, generic, and therapeutic class using direct lookup + CW-ALG v3."""
        candidate = (line.resolved_brand or line.medicine_name or "").strip()
        if not candidate:
            return line

        key = candidate.lower()
        resolved_brand = _CANONICAL_NAME_LOOKUP.get(key)
        generic_name = BD_ESSENTIAL_MEDICINES.get(resolved_brand, None) if resolved_brand else None
        therapeutic_class = self.class_map.get(key)

        if resolved_brand is None and self.use_cw_alg_resolution:
            cw_res = self.lexicon_gate.evaluate(candidate, ocr_confidence=0.88)
            if cw_res.resolved_text and not cw_res.oov_abstained:
                resolved_brand = cw_res.resolved_text
                generic_name = cw_res.generic_name
                therapeutic_class = self.class_map.get(resolved_brand.lower())
                if therapeutic_class is None and generic_name:
                    therapeutic_class = self.class_map.get(generic_name.lower())

        if therapeutic_class is None and generic_name:
            therapeutic_class = self.class_map.get(generic_name.lower())

        return ParsedPrescriptionLine(
            raw_line=line.raw_line,
            medicine_name=line.medicine_name,
            dosage_form=line.dosage_form,
            strength_mg=line.strength_mg,
            strength_text=line.strength_text,
            schedule=line.schedule,
            frequency_code=line.frequency_code,
            daily_doses=line.daily_doses,
            daily_dose_mg=line.daily_dose_mg,
            duration_days=line.duration_days,
            resolved_brand=resolved_brand or line.medicine_name,
            generic_name=generic_name or line.generic_name,
            therapeutic_class=therapeutic_class or line.therapeutic_class,
        )

    @staticmethod
    def _combine_severities(anomalies: Sequence[ClinicalAnomaly]) -> float:
        """Bounded noisy-OR aggregation of anomaly severities into [0.0, 1.0]."""
        if not anomalies:
            return 0.0
        survival = 1.0
        for item in anomalies:
            sev = max(0.0, min(1.0, float(item.severity)))
            survival *= 1.0 - sev
        return round(max(0.0, min(1.0, 1.0 - survival)), 4)

    def _get_dosage_bounds(self, line: ParsedPrescriptionLine) -> tuple[float, float, float] | None:
        for key in (
            (line.resolved_brand or "").lower(),
            (line.medicine_name or "").lower(),
            (line.generic_name or "").lower(),
        ):
            if key and key in DOSAGE_BOUNDS_MG:
                return DOSAGE_BOUNDS_MG[key]
        if line.therapeutic_class and line.therapeutic_class in _CLASS_FALLBACK_BOUNDS_MG:
            return _CLASS_FALLBACK_BOUNDS_MG[line.therapeutic_class]
        return None

    def evaluate(
        self,
        prescription: str | Sequence[str | ParsedPrescriptionLine],
    ) -> ClinicalPlausibilityReport:
        """Evaluate a prescription for duplicate same-class therapy and implausible dosages."""
        if isinstance(prescription, str):
            raw_parsed = self.parser.parse_prescription(prescription)
        else:
            raw_parsed = [
                item if isinstance(item, ParsedPrescriptionLine) else self.parser.parse_line(str(item))
                for item in prescription
            ]

        resolved_lines = [self._resolve_line(ln) for ln in raw_parsed]
        anomalies: list[ClinicalAnomaly] = []

        # 1. Group medicines by therapeutic class to detect duplicate same-class therapy
        class_to_meds: dict[str, list[str]] = {}
        for ln in resolved_lines:
            if ln.therapeutic_class:
                med_label = ln.resolved_brand or ln.medicine_name or "Unknown"
                class_to_meds.setdefault(ln.therapeutic_class, []).append(med_label)

        class_counts = {cls: len(meds) for cls, meds in class_to_meds.items()}
        duplicate_classes: dict[str, list[str]] = {}

        for cls_name, meds in class_to_meds.items():
            if len(meds) >= 2:
                duplicate_classes[cls_name] = list(meds)
                # Duplicate PPIs/Analgesics/Antihistamines/Antibiotics strongly signal copy-paste Rx fraud
                base_sev = 0.68 if cls_name in ("PPI", "ANALGESIC", "ANTIHISTAMINE") else 0.55
                extra_sev = min(0.25, 0.12 * (len(meds) - 2))
                anomalies.append(
                    ClinicalAnomaly(
                        code="DUPLICATE_THERAPEUTIC_CLASS",
                        severity=round(min(0.95, base_sev + extra_sev), 4),
                        therapeutic_class=cls_name,
                        medicines=tuple(meds),
                        detail=(
                            f"Duplicate {cls_name} therapy detected ({', '.join(meds)}); "
                            "common in fabricated copy-paste fundraising prescriptions."
                        ),
                    )
                )

        # 2. Check unit strength, total daily dose, and treatment duration plausibility
        for ln in resolved_lines:
            med_label = ln.resolved_brand or ln.medicine_name or "Unknown"
            bounds = self._get_dosage_bounds(ln)

            if bounds is not None and ln.strength_mg is not None:
                min_unit, max_unit, max_daily = bounds
                if ln.strength_mg > max_unit:
                    ratio = ln.strength_mg / max_unit
                    sev = min(0.95, 0.72 + 0.05 * min(4.6, ratio - 1.0))
                    anomalies.append(
                        ClinicalAnomaly(
                            code="IMPLAUSIBLE_UNIT_DOSAGE",
                            severity=round(sev, 4),
                            therapeutic_class=ln.therapeutic_class,
                            medicines=(med_label,),
                            detail=(
                                f"{med_label} unit strength {ln.strength_mg:g}mg exceeds "
                                f"clinical upper bound {max_unit:g}mg."
                            ),
                        )
                    )
                elif ln.strength_mg < min_unit:
                    anomalies.append(
                        ClinicalAnomaly(
                            code="IMPLAUSIBLE_UNIT_DOSAGE",
                            severity=0.55,
                            therapeutic_class=ln.therapeutic_class,
                            medicines=(med_label,),
                            detail=(
                                f"{med_label} unit strength {ln.strength_mg:g}mg is below "
                                f"clinical lower bound {min_unit:g}mg."
                            ),
                        )
                    )

                if ln.daily_dose_mg is not None and ln.daily_dose_mg > max_daily:
                    ratio = ln.daily_dose_mg / max_daily
                    sev = min(0.95, 0.70 + 0.06 * min(4.0, ratio - 1.0))
                    anomalies.append(
                        ClinicalAnomaly(
                            code="IMPLAUSIBLE_DAILY_DOSAGE",
                            severity=round(sev, 4),
                            therapeutic_class=ln.therapeutic_class,
                            medicines=(med_label,),
                            detail=(
                                f"{med_label} daily dose {ln.daily_dose_mg:g}mg/day exceeds "
                                f"clinical maximum {max_daily:g}mg/day."
                            ),
                        )
                    )

            if ln.duration_days is not None:
                if ln.therapeutic_class == "ANTIBIOTIC" and ln.duration_days > 30:
                    anomalies.append(
                        ClinicalAnomaly(
                            code="IMPLAUSIBLE_DURATION",
                            severity=0.55,
                            therapeutic_class=ln.therapeutic_class,
                            medicines=(med_label,),
                            detail=(
                                f"Antibiotic {med_label} duration ({ln.duration_days} days) "
                                "exceeds standard outpatient course."
                            ),
                        )
                    )
                elif ln.duration_days > 365 or ln.duration_days <= 0:
                    anomalies.append(
                        ClinicalAnomaly(
                            code="IMPLAUSIBLE_DURATION",
                            severity=0.60,
                            therapeutic_class=ln.therapeutic_class,
                            medicines=(med_label,),
                            detail=f"Implausible prescription duration: {ln.duration_days} days.",
                        )
                    )

        score = self._combine_severities(anomalies)
        return ClinicalPlausibilityReport(
            parsed_lines=resolved_lines,
            anomalies=anomalies,
            clinical_anomaly_score=score,
            is_plausible=score < self.plausibility_threshold,
            class_counts=class_counts,
            duplicate_classes=duplicate_classes,
        )


__all__ = [
    "DOSAGE_BOUNDS_MG",
    "MEDICINE_TO_CLASS",
    "THERAPEUTIC_CLASSES",
    "ClinicalAnomaly",
    "ClinicalPlausibilityGuard",
    "ClinicalPlausibilityReport",
    "ParsedPrescriptionLine",
    "RxDosageParser",
]
