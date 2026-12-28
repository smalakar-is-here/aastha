"""One correction of the service that the second run uses and that is not yet part of ml/src.

In an appeal with Latin letters, extract.py reads the name only up to the first period: "My brother Md. Habib Ali" gives
"Md", and "My brother R. Uddin" gives nothing. Titles ("Md.", "Mst.") and initials are very common in Bangladesh. The
corrected pattern skips a title and keeps initials. Found on a development block (seed 9399) on 2026-12-26, before the
blocks of the second run were generated.

To adopt it in the service, replace the third entry of _NAME_PATTERNS in ml/src/aastha_ml/document_ai/extract.py.
"""
import re

from aastha_ml.document_ai import extract

NAME_AFTER_RELATIVE = re.compile(
    r"(?:(?i:my|amar|amr)\s+(?i:brother|sister|father|mother|son|daughter|husband|wife|friend|vai|bhai|bon|baba|ma|chele|meye))\s+"
    r"(?:(?i:md|mohd|mst|mrs|mr|ms|dr)\b\.?\s+)?((?:[A-Z]\.\s*){0,3}[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})")
assert "amar" in extract._NAME_PATTERNS[2].pattern and "chele" in extract._NAME_PATTERNS[2].pattern  # the rule that is replaced
extract._NAME_PATTERNS[2] = NAME_AFTER_RELATIVE
