# syntax=docker/dockerfile:1
# =============================================================================
# erp-hybrid-rag — image tunggal untuk API (FastAPI) dan UI (Streamlit)
# Build:  docker build -t erp-hybrid-rag:1.0.0 .
# Run API: docker run --rm -p 8000:8000 --env-file .env erp-hybrid-rag:1.0.0
# Run UI:  docker run --rm -p 8501:8501 --env-file .env \
#           erp-hybrid-rag:1.0.0 \
#           streamlit run src/ui/app.py --server.address 0.0.0.0 --server.port 8501
# =============================================================================
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/app/.cache/huggingface

# libgomp1 dibutuhkan oleh wheel PyTorch (dipakai sentence-transformers),
# curl dipakai oleh HEALTHCHECK.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Torch varian CPU dipasang lebih dulu agar image tidak menarik wheel CUDA (~2 GB).
RUN pip install --upgrade pip \
    && pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY . .

# Direktori artefak indeks (BM25 + embedding cache) dibuat saat ingest.
RUN mkdir -p /app/index

EXPOSE 8000 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD curl -fsS "http://localhost:${API_PORT:-8000}/api/v1/health" || exit 1

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
