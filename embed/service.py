"""Embedding service: ONE copy of BAAI/bge-m3 shared by the API and the Celery worker.

Why a separate container: the model needs ~2.3 GB of RAM per process, and the API alone runs 4 workers plus 2
Celery processes. One service = one copy. It listens on the internal Docker network only (not exposed by Caddy).
"""
import os
import threading
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import FastAPI
from pydantic import BaseModel, Field

MODEL_NAME = os.environ.get("EMBED_MODEL", "BAAI/bge-m3")
MAX_TOKENS = int(os.environ.get("EMBED_MAX_TOKENS", "1024"))  # bge-m3 supports 8192; 1024 covers a long CV, keeps RAM/time sane
_lock = threading.Lock()  # one encode at a time: bounded memory, torch already uses all cores


@lru_cache
def model():
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(MODEL_NAME, device="cpu")
    m.max_seq_length = MAX_TOKENS
    return m


@asynccontextmanager
async def lifespan(_: FastAPI):
    model()  # load at start so the first request is not a 60 s download/load
    yield


app = FastAPI(title="embed", lifespan=lifespan)


class EmbedIn(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=64)


@app.get("/health")
def health():
    return {"model": MODEL_NAME, "max_tokens": MAX_TOKENS, "loaded": model.cache_info().currsize > 0}


@app.post("/embed")
def embed(body: EmbedIn):
    texts = [t[:8000] for t in body.texts]
    with _lock:
        vectors = model().encode(texts, normalize_embeddings=True, batch_size=8)
    return {"model": MODEL_NAME, "dim": int(vectors.shape[1]), "vectors": vectors.tolist()}
