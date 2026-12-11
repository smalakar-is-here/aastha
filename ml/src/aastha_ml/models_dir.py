"""Where fine-tuned model artifacts live (not shipped in the package; mounted in Docker at /models).

Order: $AASTHA_MODELS_DIR, then ml/models/ next to the source tree (development checkout).
"""
from __future__ import annotations

import os
from pathlib import Path


def models_dir() -> Path | None:
    env = os.environ.get("AASTHA_MODELS_DIR")
    if env:
        return Path(env)
    dev = Path(__file__).resolve().parents[2] / "models"  # ml/src/aastha_ml -> ml/models
    return dev if dev.is_dir() else None


def model_path(name: str) -> str | None:
    d = models_dir()
    return str(d / name) if d and (d / name).exists() else None
