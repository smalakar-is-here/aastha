#!/usr/bin/env python3
"""Offline validator & CW-ALG v3 reference lookup for Project AASTHA v0.2.0 lexicons.

Verifies:
1. Schema integrity of bd_essential_medicines_v020.json (>= 60 entries) and rx_confusion_weights.json.
2. Zero duplicate ids, canonical_names (case-insensitive), and normalized_keys.
3. All confusion weights strictly within [0.0, 1.0] with zero duplicate substitution pairs.
4. End-to-end CW-ALG v3 confusion-weighted lookup on realistic handwritten OCR misreads.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

LEXICON_DIR = Path(__file__).resolve().parent
MEDICINES_FILE = LEXICON_DIR / "bd_essential_medicines_v020.json"
WEIGHTS_FILE = LEXICON_DIR / "rx_confusion_weights.json"

REQUIRED_MED_TOP_KEYS = {
    "schema_version",
    "version",
    "project",
    "target_component",
    "region",
    "updated_at",
    "offline_ready",
    "entry_count",
    "entries",
}

REQUIRED_ENTRY_KEYS = {
    "id",
    "canonical_name",
    "normalized_key",
    "entry_type",
    "generic_name",
    "manufacturer_common",
    "therapeutic_class",
    "dosage_forms",
    "common_dosages",
    "aliases",
    "ocr_confusions",
    "rx_frequency_tier",
}

REQUIRED_WEIGHT_TOP_KEYS = {
    "schema_version",
    "version",
    "project",
    "algorithm",
    "updated_at",
    "default_costs",
    "confusion_groups",
    "single_char_substitutions",
    "multi_char_confusions",
    "directed_overrides",
}

REQUIRED_CORE_PAIRS = [
    ("l", "1"),
    ("l", "I"),
    ("o", "0"),
    ("o", "a"),
    ("n", "m"),
    ("n", "r"),
    ("c", "e"),
    ("u", "v"),
    ("s", "5"),
    ("p", "q"),
]


def _is_valid_weight(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0.0 <= float(value) <= 1.0


def validate_medicines(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    missing_top = REQUIRED_MED_TOP_KEYS - set(data.keys())
    if missing_top:
        errors.append(f"Missing top-level keys in medicines lexicon: {sorted(missing_top)}")

    entries = data.get("entries")
    if not isinstance(entries, list):
        return errors + ["'entries' must be a JSON array"]

    if len(entries) < 60:
        errors.append(f"Expected >= 60 curated entries, found {len(entries)}")

    if data.get("entry_count") != len(entries):
        errors.append(f"entry_count ({data.get('entry_count')}) != len(entries) ({len(entries)})")

    seen_ids: set[str] = set()
    seen_canonicals: set[str] = set()
    seen_norm_keys: set[str] = set()

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"Entry {idx} is not an object")
            continue
        missing = REQUIRED_ENTRY_KEYS - set(entry.keys())
        if missing:
            errors.append(f"Entry {idx} missing keys: {sorted(missing)}")
            continue

        for str_field in ("id", "canonical_name", "normalized_key", "generic_name", "manufacturer_common", "therapeutic_class"):
            if not isinstance(entry[str_field], str) or not entry[str_field].strip():
                errors.append(f"Entry {idx} ({entry.get('canonical_name')}) invalid string field '{str_field}'")

        for list_field in ("dosage_forms", "common_dosages", "aliases", "ocr_confusions"):
            val = entry[list_field]
            if not isinstance(val, list) or len(val) == 0 or not all(isinstance(x, str) and x.strip() for x in val):
                errors.append(f"Entry {idx} ({entry.get('canonical_name')}) invalid list field '{list_field}'")

        if entry["entry_type"] not in {"brand", "generic"}:
            errors.append(f"Entry {idx} invalid entry_type: {entry['entry_type']}")

        if entry["rx_frequency_tier"] not in {"high", "medium", "low"}:
            errors.append(f"Entry {idx} invalid rx_frequency_tier: {entry['rx_frequency_tier']}")

        eid = entry["id"]
        cname = entry["canonical_name"].strip().lower()
        nkey = entry["normalized_key"].strip().lower()

        if eid in seen_ids:
            errors.append(f"Duplicate id: {eid}")
        seen_ids.add(eid)

        if cname in seen_canonicals:
            errors.append(f"Duplicate canonical_name: {entry['canonical_name']}")
        seen_canonicals.add(cname)

        if nkey in seen_norm_keys:
            errors.append(f"Duplicate normalized_key: {nkey}")
        seen_norm_keys.add(nkey)

    return errors


def validate_weights(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    missing_top = REQUIRED_WEIGHT_TOP_KEYS - set(data.keys())
    if missing_top:
        errors.append(f"Missing top-level keys in confusion weights: {sorted(missing_top)}")

    defaults = data.get("default_costs", {})
    for k in ("substitution", "insertion", "deletion", "transposition", "case_mismatch"):
        if k not in defaults or not _is_valid_weight(defaults[k]):
            errors.append(f"Invalid default_costs['{k}']: {defaults.get(k)}")

    seen_single: set[tuple[str, str]] = set()
    for idx, row in enumerate(data.get("single_char_substitutions", [])):
        src, dst, cost = row.get("src"), row.get("dst"), row.get("cost")
        if not isinstance(src, str) or len(src) != 1 or not isinstance(dst, str) or len(dst) != 1 or src == dst:
            errors.append(f"single_char_substitutions[{idx}] invalid src/dst: {src!r} -> {dst!r}")
            continue
        if not _is_valid_weight(cost):
            errors.append(f"single_char_substitutions[{idx}] cost out of [0, 1]: {cost}")
        pair = tuple(sorted((src, dst)))
        if pair in seen_single:
            errors.append(f"Duplicate single_char_substitutions pair: {pair}")
        seen_single.add(pair)

    for a, b in REQUIRED_CORE_PAIRS:
        if tuple(sorted((a, b))) not in seen_single:
            errors.append(f"Missing required core confusion pair: ({a!r}, {b!r})")

    seen_multi: set[tuple[str, str]] = set()
    for idx, row in enumerate(data.get("multi_char_confusions", [])):
        src, dst, cost = row.get("src"), row.get("dst"), row.get("cost")
        if not isinstance(src, str) or not isinstance(dst, str) or not src or not dst or src == dst:
            errors.append(f"multi_char_confusions[{idx}] invalid src/dst: {src!r} -> {dst!r}")
            continue
        if max(len(src), len(dst)) < 2:
            errors.append(f"multi_char_confusions[{idx}] must include multi-char token: {src!r} -> {dst!r}")
        if not _is_valid_weight(cost):
            errors.append(f"multi_char_confusions[{idx}] cost out of [0, 1]: {cost}")
        pair = tuple(sorted((src, dst)))
        if pair in seen_multi:
            errors.append(f"Duplicate multi_char_confusions pair: {pair}")
        seen_multi.add(pair)

    for idx, row in enumerate(data.get("directed_overrides", [])):
        src, dst, cost = row.get("src"), row.get("dst"), row.get("cost")
        if not isinstance(src, str) or not isinstance(dst, str) or not src or not dst or src == dst:
            errors.append(f"directed_overrides[{idx}] invalid src/dst: {src!r} -> {dst!r}")
        if not _is_valid_weight(cost):
            errors.append(f"directed_overrides[{idx}] cost out of [0, 1]: {cost}")

    return errors


class CWAlgV3Lookup:
    """Reference CW-ALG v3 confusion-weighted lexicon matcher."""

    def __init__(self, med_data: dict[str, Any], weight_data: dict[str, Any]) -> None:
        self.entries = med_data["entries"]
        self.defaults = weight_data["default_costs"]
        self.sub_cost: dict[tuple[str, str], float] = {}
        symmetric = bool(weight_data.get("symmetric_default", True))

        for row in weight_data["single_char_substitutions"]:
            s, d, c = row["src"], row["dst"], float(row["cost"])
            self.sub_cost[(s, d)] = c
            if symmetric:
                self.sub_cost[(d, s)] = c
            # Also populate lowercase equivalents if not already set
            sl, dl = s.lower(), d.lower()
            if sl != dl:
                self.sub_cost.setdefault((sl, dl), c)
                if symmetric:
                    self.sub_cost.setdefault((dl, sl), c)

        for row in weight_data.get("directed_overrides", []):
            self.sub_cost[(row["src"], row["dst"])] = float(row["cost"])

        self.multi_cost: dict[tuple[str, str], float] = {}
        for row in weight_data.get("multi_char_confusions", []):
            s, d, c = row["src"].lower(), row["dst"].lower(), float(row["cost"])
            self.multi_cost[(s, d)] = c
            if symmetric:
                self.multi_cost[(d, s)] = c

    def _char_cost(self, a: str, b: str) -> float:
        if a == b:
            return 0.0
        if a.lower() == b.lower():
            return float(self.defaults["case_mismatch"])
        if (a, b) in self.sub_cost:
            return self.sub_cost[(a, b)]
        if (a.lower(), b.lower()) in self.sub_cost:
            return self.sub_cost[(a.lower(), b.lower())]
        return float(self.defaults["substitution"])

    def distance(self, ocr_token: str, target: str) -> float:
        s = ocr_token.strip()
        t = target.strip()
        n, m = len(s), len(t)
        ins_c = float(self.defaults["insertion"])
        del_c = float(self.defaults["deletion"])
        trans_c = float(self.defaults["transposition"])

        dp = [[0.0] * (m + 1) for _ in range(n + 1)]
        for i in range(1, n + 1):
            dp[i][0] = i * del_c
        for j in range(1, m + 1):
            dp[0][j] = j * ins_c

        sl, tl = s.lower(), t.lower()
        for i in range(1, n + 1):
            for j in range(1, m + 1):
                best = min(
                    dp[i - 1][j] + del_c,
                    dp[i][j - 1] + ins_c,
                    dp[i - 1][j - 1] + self._char_cost(s[i - 1], t[j - 1]),
                )
                # Adjacent transposition
                if i >= 2 and j >= 2 and sl[i - 1] == tl[j - 2] and sl[i - 2] == tl[j - 1]:
                    best = min(best, dp[i - 2][j - 2] + trans_c)
                # 2-to-1 and 1-to-2 cursive ligature confusions (e.g., rn <-> m, cl <-> d)
                if i >= 2 and (sl[i - 2 : i], tl[j - 1 : j]) in self.multi_cost:
                    best = min(best, dp[i - 2][j - 1] + self.multi_cost[(sl[i - 2 : i], tl[j - 1 : j])])
                if j >= 2 and (sl[i - 1 : i], tl[j - 2 : j]) in self.multi_cost:
                    best = min(best, dp[i - 1][j - 2] + self.multi_cost[(sl[i - 1 : i], tl[j - 2 : j])])
                dp[i][j] = best
        return dp[n][m]

    def lookup(self, ocr_token: str, top_k: int = 3) -> list[dict[str, Any]]:
        scored = []
        for entry in self.entries:
            cname = entry["canonical_name"]
            dist = self.distance(ocr_token, cname)
            norm_len = max(len(ocr_token.strip()), len(cname), 1)
            similarity = max(0.0, 1.0 - (dist / norm_len))
            scored.append(
                {
                    "canonical_name": cname,
                    "generic_name": entry["generic_name"],
                    "therapeutic_class": entry["therapeutic_class"],
                    "weighted_distance": round(dist, 4),
                    "similarity": round(similarity, 4),
                }
            )
        scored.sort(key=lambda x: (x["weighted_distance"], -x["similarity"], x["canonical_name"]))
        return scored[:top_k]


def run_sample_lookups(matcher: CWAlgV3Lookup) -> tuple[int, int, list[str]]:
    test_cases = [
        ("Nopa", "Napa"),
        ("Napa Extcnd", "Napa Extend"),
        ("Sec1o", "Seclo"),
        ("Serqe1", "Sergel"),
        ("Maxpr0", "Maxpro"),
        ("L0secti1", "Losectil"),
        ("M0nas", "Monas"),
        ("Fex0", "Fexo"),
        ("Azithr0", "Azithro"),
        ("Cef-5", "Cef-3"),
        ("Amd0ca1", "Amdocal"),
        ("0sarti1", "Osartil"),
        ("Cornet", "Comet"),
        ("Metf0", "Metfo"),
        ("Histacln", "Histacin"),
        ("Alatr0l", "Alatrol"),
        ("Tufni1", "Tufnil"),
        ("Ren0va", "Renova"),
    ]
    passed = 0
    failures: list[str] = []
    for ocr_input, expected in test_cases:
        top = matcher.lookup(ocr_input, top_k=1)[0]
        ok = top["canonical_name"] == expected
        status = "PASS" if ok else "FAIL"
        print(
            f"  [{status}] OCR='{ocr_input:<12}' -> '{top['canonical_name']:<12}' "
            f"(generic={top['generic_name']}, dist={top['weighted_distance']:.3f}, sim={top['similarity']:.3f})"
        )
        if ok:
            passed += 1
        else:
            failures.append(f"OCR='{ocr_input}' expected '{expected}', got '{top['canonical_name']}'")
    return passed, len(test_cases), failures


def main() -> int:
    print("=== Project AASTHA v0.2.0 — Clinical Pharmacy Lexicon & CW-ALG v3 Validator ===")
    med_data = json.loads(MEDICINES_FILE.read_text(encoding="utf-8"))
    weight_data = json.loads(WEIGHTS_FILE.read_text(encoding="utf-8"))

    med_errors = validate_medicines(med_data)
    weight_errors = validate_weights(weight_data)

    print(f"\n[1/3] Medicine Lexicon Schema & Uniqueness ({med_data.get('entry_count')} entries): "
          f"{'PASS' if not med_errors else 'FAIL'}")
    for err in med_errors:
        print(f"  ERROR: {err}")

    single_n = len(weight_data.get("single_char_substitutions", []))
    multi_n = len(weight_data.get("multi_char_confusions", []))
    dir_n = len(weight_data.get("directed_overrides", []))
    print(f"[2/3] Confusion Weights Schema & [0,1] Bounds "
          f"({single_n} single-char, {multi_n} multi-char, {dir_n} directed): "
          f"{'PASS' if not weight_errors else 'FAIL'}")
    for err in weight_errors:
        print(f"  ERROR: {err}")

    print("\n[3/3] CW-ALG v3 Sample Handwritten OCR Lookups:")
    matcher = CWAlgV3Lookup(med_data, weight_data)
    passed, total, lookup_errors = run_sample_lookups(matcher)
    print(f"  Lookup accuracy: {passed}/{total} ({100.0 * passed / total:.1f}%)")

    all_errors = med_errors + weight_errors + lookup_errors
    print("\n=== FINAL VERDICT:", "100% PASS ===" if not all_errors else f"FAIL ({len(all_errors)} issues) ===")
    return 0 if not all_errors else 1


if __name__ == "__main__":
    sys.exit(main())
