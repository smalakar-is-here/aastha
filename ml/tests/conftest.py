import os

# unit tests exercise logic, not OCR models (OCR has its own benchmark: scripts/eval_ocr.py)
os.environ.setdefault("AASTHA_OCR_BACKEND", "none")
os.environ.setdefault("AASTHA_RATE_PER_MINUTE", "0")  # the stress test sends 500 requests at once; the limit has its own test
os.environ.setdefault("AASTHA_NER", "0")  # rules-only in unit tests; NER is checked in tests/test_models.py when installed
