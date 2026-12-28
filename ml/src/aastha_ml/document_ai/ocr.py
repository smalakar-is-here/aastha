"""OCR backends behind one interface: ocr_image(img) -> (text, mean_confidence).

Backends (env AASTHA_OCR_BACKEND, default "easyocr"):
  easyocr    - EasyOCR, Bangla (gen1) + English, GPU if available. Weights in ~/.EasyOCR/model
               (relayed to the VM; HF/GitHub are blocked there).
  tesseract  - Tesseract LSTM 'ben+eng' via the tesseract CLI (needs the binary + tessdata_best).
  none       - disabled; callers must send document text.

Text is returned line by line (boxes grouped by vertical position, read left to right) so that
downstream field extraction sees "Total: Tk 2,50,000" on one line.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from functools import lru_cache

import numpy as np
from PIL import Image

BACKEND = os.environ.get("AASTHA_OCR_BACKEND", "easyocr")
TESSERACT = os.environ.get("AASTHA_TESSERACT", shutil.which("tesseract") or "")
TESSDATA = os.environ.get("AASTHA_TESSDATA", "")

# Post-OCR fixes for frequent Bangla OCR confusions in field labels
_FIXES = [("নামৎ", "নাম:"), ("খরচ০", "খরচ:"), ("মোট০", "মোট:")]


@lru_cache(maxsize=1)
def _easyocr_reader():
    import easyocr
    import torch
    torch.set_num_threads(int(os.environ.get("AASTHA_TORCH_THREADS", "2")))  # VM CPUs are oversubscribed
    return easyocr.Reader(["bn", "en"], gpu=torch.cuda.is_available(), download_enabled=False, verbose=False)


def _group_lines(results: list) -> tuple[str, float]:
    """EasyOCR boxes -> text lines. results: [(box, text, conf)]"""
    if not results:
        return "", 0.0
    items = []
    for box, txt, conf in results:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        items.append(((min(ys) + max(ys)) / 2, max(ys) - min(ys), min(xs), txt, conf))
    items.sort()
    lines: list[list] = []
    line_ys: list[float] = []
    for yc, h, x, txt, conf in items:
        if lines and abs(yc - np.mean(line_ys)) <= 0.5 * h:  # same line as the current one
            lines[-1].append((x, txt, conf))
            line_ys.append(yc)
        else:
            lines.append([(x, txt, conf)])
            line_ys = [yc]
    text = "\n".join(" ".join(t for _, t, _ in sorted(ln)) for ln in lines)
    conf = float(np.mean([c for *_, c in items]))
    return text, conf


def _post(text: str) -> str:
    for a, b in _FIXES:
        text = text.replace(a, b)
    return text


def _ocr_easyocr(img: Image.Image) -> tuple[str, float]:
    res = _easyocr_reader().readtext(np.array(img.convert("RGB")))
    text, conf = _group_lines(res)
    return _post(text), conf


def _ocr_tesseract(img: Image.Image) -> tuple[str, float]:
    if not TESSERACT:
        raise RuntimeError("tesseract binary not found (set AASTHA_TESSERACT)")
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        img.convert("RGB").save(f.name)
        cmd = [TESSERACT, f.name, "stdout", "-l", "ben+eng", "--psm", "4"]
        if TESSDATA:
            cmd[1:1] = ["--tessdata-dir", TESSDATA]
        # OMP_THREAD_LIMIT=1: on the oversubscribed VM, multi-threaded tesseract spins/hangs
        # (measured: 1 thread 1.2 s/page, 4 threads > 400 s)
        env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env, check=False)  # looked at below
    if out.returncode:
        raise RuntimeError(out.stderr[-300:])
    return _post(out.stdout.strip()), -1.0  # CLI text mode has no confidence


def ocr_available() -> bool:
    if BACKEND == "none":
        return False
    if BACKEND == "tesseract":
        return bool(TESSERACT)
    try:
        import easyocr  # noqa: F401
        return True
    except ImportError:
        return False


def ocr_image(img: Image.Image, backend: str | None = None) -> tuple[str, float]:
    """Return (text, confidence in 0..1, or -1 if the backend gives none). Raises RuntimeError if unavailable."""
    b = backend or BACKEND
    if b == "easyocr":
        try:
            return _ocr_easyocr(img)
        except ImportError as e:
            raise RuntimeError(f"easyocr not installed: {e}") from e
    if b == "tesseract":
        return _ocr_tesseract(img)
    raise RuntimeError("OCR disabled (AASTHA_OCR_BACKEND=none). Send document 'text' instead.")
