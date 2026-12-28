# Aastha ML service: FastAPI (+ Gradio demo at /demo), CPU-only.
#   docker build -t aastha-ml .                              # full image: OCR + NER + handwriting runtimes
#   docker build -t aastha-ml:slim --build-arg OCR=none .    # text-only image (clients send document text)
#   docker run -p 8000:8000 -v $PWD/models:/models:ro -e AASTHA_HMAC_KEY=change-me aastha-ml
# Fine-tuned models (NER, handwriting) are mounted at /models (scripts/stage_models.py builds the folder);
# without them the service runs rules + OCR only and /health reports ner/handwriting as unavailable.
# API docs: http://localhost:8000/docs   Demo: http://localhost:8000/demo
FROM python:3.12-slim

ARG OCR=easyocr
ENV GRADIO_ANALYTICS_ENABLED=False HF_HUB_DISABLE_TELEMETRY=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    AASTHA_OCR_BACKEND=${OCR} AASTHA_DEMO=1 AASTHA_MODELS_DIR=/models AASTHA_TORCH_THREADS=4 \
    USE_HUB_KERNELS=NO HF_HUB_OFFLINE=1 EASYOCR_MODULE_PATH=/opt/easyocr

RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# 1) dependencies (cached layer; only rebuilt when this list changes). CPU torch keeps the image small.
RUN pip install "pydantic>=2" fastapi uvicorn python-multipart pillow imagehash numpy rapidfuzz networkx \
        "gradio>=5" "xgboost>=2" scikit-learn pandas \
        "pypdfium2>=4.30" "psycopg[binary]>=3.2" && \
    if [ "$OCR" = "easyocr" ]; then \
      pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu && \
      pip install easyocr "transformers>=4.45" sentencepiece && \
      python -c "import easyocr; easyocr.Reader(['bn','en'], gpu=False, model_storage_directory='/opt/easyocr/model')"; \
    fi

# 2) the package itself (fast layer)
WORKDIR /app
COPY pyproject.toml MANIFEST.in README.md ./
COPY src ./src
RUN pip install --no-deps . && useradd -m aastha && mkdir -p /data && chown -R aastha /opt /data 2>/dev/null; true

USER aastha
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "aastha_ml.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
