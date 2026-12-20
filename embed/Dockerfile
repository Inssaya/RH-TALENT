# Embedding service (BAAI/bge-m3). Build context is the repository root:  docker compose build embed
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 HF_HOME=/models

# Optional extra CA certificates (corporate proxy), same convention as the backend image.
COPY ca/ /usr/local/share/ca-certificates/extra/
RUN update-ca-certificates
ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt PIP_CERT=/etc/ssl/certs/ca-certificates.crt

# CPU-only PyTorch (~200 MB). The default PyPI wheel drags ~2.5 GB of CUDA libraries this server never uses.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install "sentence-transformers>=3" "fastapi>=0.115" "uvicorn>=0.30"

WORKDIR /srv
COPY embed/service.py ./service.py
RUN useradd -r -u 1000 -m app && mkdir -p /models && chown -R app:app /models
USER app
EXPOSE 8001
# The model (~2.3 GB) is downloaded on first start into the /models volume, then reused.
HEALTHCHECK --interval=30s --timeout=10s --start-period=600s --retries=5 \
  CMD python -c "import urllib.request,json;assert json.load(urllib.request.urlopen('http://localhost:8001/health',timeout=8))['loaded']" || exit 1
CMD ["uvicorn", "service:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "1"]
