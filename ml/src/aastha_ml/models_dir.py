"""Where fine-tuned model artifacts live (not shipped in the package; mounted in Docker at /models).

Order: $AASTHA_MODELS_DIR, then ml/models/ next to the source tree (development checkout).
"""
from __future__ import annotations

import logging
import os
from pathlib import Path


def models_dir() -> Path | None:
    env = os.environ.get("AASTHA_MODELS_DIR")
    if env:
        return Path(env)
    dev = Path(__file__).resolve().parents[2] / "models"  # ml/src/aastha_ml -> ml/models
    return dev if dev.is_dir() else None


def _not_downloaded(folder: Path) -> bool:
    """A clone without Git LFS has a text of about 130 bytes in place of each large file."""
    return any(f.is_file() and f.stat().st_size < 1024 and f.read_bytes().startswith(b"version https://git-lfs")
               for f in folder.glob("*"))


def model_path(name: str) -> str | None:
    d = models_dir()
    if not d or not (d / name).exists():
        return None
    if _not_downloaded(d / name):
        logging.getLogger(__name__).warning("Model %s is not downloaded (run: git lfs pull). The service runs without it.", name)
        return None
    return str(d / name)
