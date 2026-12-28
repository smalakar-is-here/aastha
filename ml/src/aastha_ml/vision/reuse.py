"""Image / document reuse detection with perceptual hashing.

pHash survives re-compression, resizing and small edits (screenshots of the same report).
v1 adds visual embeddings (CLIP/DINO) + pgvector for crops and heavier edits.
"""
from __future__ import annotations

import base64
import io

import imagehash
from PIL import Image

HASH_SIZE = 16      # 256-bit pHash: 64-bit pHash cannot tell same-template forms apart (eval_v0)
HAMMING_REUSE = 24  # measured: reused copies <= 8, different docs on same template >= 56 (of 256)
FORMATS = ("JPEG", "PNG", "WEBP")  # no rare formats: their readers had most of the security holes
MAX_PIXELS = 64_000_000  # a small file can unpack to gigabytes


class UnreadableImage(ValueError):
    """The file cannot be opened (damaged, protected, too many pixels, not Base64)."""


def decode_bytes(b64: str) -> bytes:
    if "," in b64[:100]:  # strip data-URL prefix
        b64 = b64.split(",", 1)[1]
    try:
        return base64.b64decode(b64)
    except ValueError as e:
        raise UnreadableImage("The file could not be opened; send it as Base64.") from e


def is_pdf(raw: bytes) -> bool:
    return b"%PDF-" in raw[:1024]


def open_image(raw: bytes) -> Image.Image:
    if is_pdf(raw):
        raise UnreadableImage("A PDF is only accepted as a document; send a PNG, JPG or WebP image here.")
    try:
        img = Image.open(io.BytesIO(raw), formats=FORMATS)
        if img.width * img.height > MAX_PIXELS:  # known before the pixels are unpacked
            raise UnreadableImage(f"The image has more than {MAX_PIXELS // 1_000_000} million pixels.")
        return img.convert("RGB")
    except (OSError, SyntaxError, Image.DecompressionBombError) as e:
        raise UnreadableImage("The image could not be opened; send a PNG, JPG or WebP image as Base64.") from e


def decode_image(b64: str) -> Image.Image:
    return open_image(decode_bytes(b64))


def phash(img: Image.Image) -> str:
    return str(imagehash.phash(img, hash_size=HASH_SIZE))


def hamming(a: str, b: str) -> int:
    return imagehash.hex_to_hash(a) - imagehash.hex_to_hash(b)
