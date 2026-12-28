"""Reads one uploaded file: a photo or scan is one page, a PDF has one or more.

The pages of a PDF are always read by OCR from the drawn page, never from the text stored in the
file: that text can differ from what a person sees.
"""
from __future__ import annotations

import io
import os
import re
import threading
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageStat

from ..vision.reuse import (
    FORMATS,
    UnreadableImage,
    decode_bytes,
    is_pdf,
    open_image,
    phash,
)
from . import ocr
from .extract import extract_fields

MAX_PAGES = int(os.environ.get("AASTHA_MAX_PDF_PAGES", "5"))
DPI, MAX_SIDE = 200, 2200  # an A4 page becomes about 1550 x 2200 pixels
_EDITORS = re.compile(r"photoshop|photopea|illustrator|gimp|canva|coreldraw|inkscape|pixlr|picsart|snapseed|paint\.net", re.IGNORECASE)
_PDFIUM = threading.Lock()  # PDFium may only be used by one thread at a time
_OCR = threading.Lock()  # one page at a time: OCR already uses several cores, and loads its models once


@dataclass
class FileContent:
    text: str | None
    confidence: float | None = None
    hashes: list[str] = field(default_factory=list)  # fingerprints for finding a reused document
    pages: int = 1
    pages_read: int = 1
    ocr_error: str | None = None
    editor: str | None = None  # the program for editing pictures that saved the file, if the file says so


def _editor(*values: object) -> str | None:
    m = _EDITORS.search(" ".join(str(v) for v in values if v))
    return m.group(0) if m else None


def _image_editor(raw: bytes) -> str | None:
    try:
        with Image.open(io.BytesIO(raw), formats=FORMATS) as img:
            return _editor(img.getexif().get(305), img.info.get("Software"))  # 305: the EXIF field Software
    except Exception:  # noqa: BLE001 - damaged extra data must not stop the reading of a good picture
        return None


def _pdf_pages(raw: bytes) -> tuple[list[Image.Image], int, str | None]:
    import pypdfium2 as pdfium

    with _PDFIUM:
        try:
            pdf = pdfium.PdfDocument(raw)
        except pdfium.PdfiumError as e:
            raise UnreadableImage("The PDF could not be opened: it is damaged or has a password.") from e
        try:
            pdf.init_forms()  # draws the values typed into form fields
            pages = []
            for i in range(min(len(pdf), MAX_PAGES)):
                page = pdf[i]
                scale = min(DPI / 72, MAX_SIDE / max(page.get_size()))
                pages.append(page.render(scale=scale).to_pil().convert("RGB"))
            if not pages:
                raise UnreadableImage("The PDF has no pages.")
            info = pdf.get_metadata_dict()
            return pages, len(pdf), _editor(info.get("Creator"), info.get("Producer"))
        except (pdfium.PdfiumError, ZeroDivisionError) as e:
            raise UnreadableImage("A page of the PDF could not be drawn.") from e
        finally:
            pdf.close()


def _empty(page: Image.Image) -> bool:
    return ImageStat.Stat(page.convert("L")).stddev[0] < 3


def _about_someone(text: str) -> bool:
    f = extract_fields(text)
    return bool(f.patient_name or f.amount_bdt)


def read_file(b64: str, text: str | None = None) -> FileContent:
    """Text (by OCR, unless `text` is given) and fingerprints. UnreadableImage if it cannot be opened.

    The first page always gets a fingerprint, a later one only if it names a patient or an amount:
    empty pages and printed information pages are the same for many honest patients.
    """
    raw = decode_bytes(b64)
    pages, total, editor = _pdf_pages(raw) if is_pdf(raw) else ([open_image(raw)], 1, _image_editor(raw))
    out = FileContent(text, pages=total, pages_read=len(pages), editor=editor)
    if len(pages) == 1 or not _empty(pages[0]):
        out.hashes.append(phash(pages[0]))
    if text:
        return out
    read = []
    try:
        for p in pages:
            with _OCR:
                read.append(ocr.ocr_image(p))
    except RuntimeError as e:
        out.ocr_error = str(e)
        return out
    out.hashes += [phash(p) for p, (t, _) in zip(pages[1:], read[1:]) if _about_someone(t)]
    out.text = "\n".join(t for t, _ in read if t)
    out.confidence = float(np.mean([c for t, c in read if t] or [c for _, c in read]))
    return out
