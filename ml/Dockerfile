# Aastha ML service: FastAPI (+ Gradio demo at /demo), CPU-only.
#   docker build -t aastha-ml .                              # full image: OCR + NER + handwriting runtimes
#   docker build -t aastha-ml:slim --build-arg OCR=none .    # text-only image (clients send document text)
#   docker run -p 8000:8000 -v $PWD/models:/models:ro -e AASTHA_HMAC_KEY=change-me aastha-ml
# Fine-tuned models (NER, handwriting) are mounted at /models (scripts/stage_models.py builds the folder);
# without them the service runs rules + OCR only and /health reports ner/handwriting as unavailable.
# API docs: http://localhost:8000/docs   Demo: http://localhost:8000/demo
FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

ARG OCR=easyocr
ENV GRADIO_ANALYTICS_ENABLED=False HF_HUB_DISABLE_TELEMETRY=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    AASTHA_OCR_BACKEND=${OCR} AASTHA_DEMO=1 AASTHA_MODELS_DIR=/models AASTHA_TORCH_THREADS=4 \
    USE_HUB_KERNELS=NO HF_HUB_OFFLINE=1 EASYOCR_MODULE_PATH=/opt/easyocr

RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# 1) dependencies: exact versions with checksums (requirements/README.md); cached until these files change
COPY requirements/base.txt requirements/ocr.txt /tmp/
RUN if [ "$OCR" = "easyocr" ]; then \
      pip install --require-hashes --index-url https://pypi.org/simple --extra-index-url https://download.pytorch.org/whl/cpu -r /tmp/ocr.txt && \
      python -c "import easyocr; easyocr.Reader(['bn','en'], gpu=False, model_storage_directory='/opt/easyocr/model')"; \
    else pip install --require-hashes -r /tmp/base.txt; fi

# 2) the package itself (fast layer)
WORKDIR /app
COPY pyproject.toml MANIFEST.in README.md ./
COPY src ./src
RUN pip install --no-deps . && useradd -m aastha && mkdir -p /data && chown -R aastha /opt /data 2>/dev/null; true

USER aastha
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "aastha_ml.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
