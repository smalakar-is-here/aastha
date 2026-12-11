"""Keyed-HMAC pseudonymous identifiers (payment numbers, beneficiary IDs).

Raw phone/payment numbers are never stored: only HMAC-SHA256(key, normalized value).
The key comes from the AASTHA_HMAC_KEY environment variable.
"""
from __future__ import annotations

import hashlib
import hmac
import os

_DEV_KEY = "aastha-dev-key-change-me"


def _key() -> bytes:
    return os.environ.get("AASTHA_HMAC_KEY", _DEV_KEY).encode()


def hmac_id(value: str, kind: str = "pay") -> str:
    norm = "".join(ch for ch in value if ch.isdigit())[-11:] if kind == "pay" else value.strip().lower()
    digest = hmac.new(_key(), f"{kind}:{norm}".encode(), hashlib.sha256).hexdigest()
    return f"{kind}_{digest[:24]}"
