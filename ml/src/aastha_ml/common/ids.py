"""Keyed-HMAC pseudonymous identifiers (payment numbers, beneficiary IDs).

Raw phone/payment numbers are never stored: only HMAC-SHA256(key, normalized value).
The key comes from the AASTHA_HMAC_KEY environment variable.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os

_DEV_KEY = "aastha-dev-key-change-me"


_warned = False


def _key() -> bytes:
    global _warned
    key = os.environ.get("AASTHA_HMAC_KEY")
    if not key and not _warned:  # the development key is public, so its pseudonyms can be reversed by trying all numbers
        logging.getLogger(__name__).warning("AASTHA_HMAC_KEY is not set: payment numbers are pseudonymized with the public development key. Set a secret key before real use.")
        _warned = True
    return (key or _DEV_KEY).encode()


def secret() -> bytes:
    """For other keys that are derived from the same secret (case_linking/desk.py)."""
    return _key()


def hmac_id(value: str, kind: str = "pay") -> str:
    norm = "".join(ch for ch in value if ch.isdigit())[-11:] if kind == "pay" else value.strip().lower()
    digest = hmac.new(_key(), f"{kind}:{norm}".encode(), hashlib.sha256).hexdigest()
    return f"{kind}_{digest[:24]}"
