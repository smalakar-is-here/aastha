#!/usr/bin/env python3
"""Bangladesh PII Redaction Guard for Project AASTHA v0.2.0.

Detects and redacts Bangladesh 10/13/17-digit National IDs (NID),
+8801[3-9]xxxxxxxx mobile/bKash/Nagad numbers, email addresses, and
bank account numbers before logging or on-chain attestation hashing.
"""

from __future__ import annotations

import hashlib
import os
import re
from typing import Dict, Tuple

NID_PATTERN = re.compile(r"\b(?:\d{10}|\d{13}|\d{17})\b")
BD_PHONE_PATTERN = re.compile(r"(?:\+?880|0)1[3-9]\d{8}\b")
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
BANK_ACCT_PATTERN = re.compile(r"\b\d{11,16}\b")


def salted_sha256(value: str, salt: str | None = None) -> str:
    """Return a salted SHA-256 hex digest suitable for on-chain/audit indexing."""
    effective_salt = salt or os.getenv("AASTHA_PII_SALT", "aastha-v020-bd-privacy-salt")
    payload = f"{effective_salt}:{value.strip()}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def redact_pii(text: str, salt: str | None = None) -> Tuple[str, Dict[str, int]]:
    """Redact Bangladesh PII from free text and return (redacted_text, counts)."""
    counts = {"nid": 0, "bd_phone": 0, "email": 0, "bank_account": 0}

    def _sub_email(match: re.Match[str]) -> str:
        counts["email"] += 1
        return f"[REDACTED_EMAIL:{salted_sha256(match.group(0), salt)[:10]}]"

    def _sub_phone(match: re.Match[str]) -> str:
        counts["bd_phone"] += 1
        return f"[REDACTED_BD_PHONE:{salted_sha256(match.group(0), salt)[:10]}]"

    def _sub_nid(match: re.Match[str]) -> str:
        counts["nid"] += 1
        return f"[REDACTED_NID:{salted_sha256(match.group(0), salt)[:10]}]"

    def _sub_bank(match: re.Match[str]) -> str:
        counts["bank_account"] += 1
        return f"[REDACTED_BANK:{salted_sha256(match.group(0), salt)[:10]}]"

    redacted = EMAIL_PATTERN.sub(_sub_email, text)
    redacted = BD_PHONE_PATTERN.sub(_sub_phone, redacted)
    redacted = NID_PATTERN.sub(_sub_nid, redacted)
    redacted = BANK_ACCT_PATTERN.sub(_sub_bank, redacted)
    return redacted, counts


def _self_test() -> None:
    sample = (
        "Patient Rahim NID 19952691234567890, bKash +8801712345678, "
        "alt 01819876543, email rahim.bd@example.com, acct 12345678901234."
    )
    cleaned, stats = redact_pii(sample)
    assert "19952691234567890" not in cleaned
    assert "01712345678" not in cleaned
    assert "01819876543" not in cleaned
    assert "rahim.bd@example.com" not in cleaned
    assert stats["nid"] >= 1
    assert stats["bd_phone"] == 2
    assert stats["email"] == 1
    print("PII_GUARD_SELF_TEST_PASS", stats)


if __name__ == "__main__":
    _self_test()
