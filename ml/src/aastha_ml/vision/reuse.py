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


class UnreadableImage(ValueError):
    """The file sent as an image cannot be opened (a PDF, a damaged file, not Base64)."""


def decode_image(b64: str) -> Image.Image:
    if "," in b64[:100]:  # strip data-URL prefix
        b64 = b64.split(",", 1)[1]
    try:
        raw = base64.b64decode(b64)
        return Image.open(io.BytesIO(raw)).convert("RGB")
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError) as e:
        kind = "PDF files are not supported: send each page as a PNG or JPG image" if b64.startswith("JVBERi") else "send a PNG, JPG or WebP image as Base64"
        raise UnreadableImage(f"The image could not be opened; {kind}.") from e


def phash(img: Image.Image) -> str:
    return str(imagehash.phash(img, hash_size=HASH_SIZE))


def hamming(a: str, b: str) -> int:
    return imagehash.hex_to_hash(a) - imagehash.hex_to_hash(b)
