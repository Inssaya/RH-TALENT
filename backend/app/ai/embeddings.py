"""Text embeddings behind one interface.

Providers:
- "hash"    deterministic, dependency-free signed feature hashing, made concept-aware by
            injecting canonical skill ids as tokens (so FR/EN/AR mentions of a skill align).
            Default: works offline with zero cost.
- "bge-m3"  BAAI/bge-m3. With EMBED_URL set (docker compose `embed` service) the API and worker call that one
            shared copy; without it, sentence-transformers is loaded in-process (install the `bge` extra).
- "mistral" mistral-embed through the API (padded/truncated to the configured dimension).
"""
import hashlib
import math
from functools import lru_cache

import numpy as np

from ..config import get_settings
from .skills import taxonomy
from .textutil import tokens

_STOP = set("le la les des de du et en un une pour avec dans sur au aux the and of to in for with on a an at by "
            "from as is are was be this that ou or par que qui est sont في من على إلى و".split())


def _bucket(tok: str, dim: int) -> tuple[int, float]:
    h = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
    idx = int.from_bytes(h[:4], "little") % dim
    sign = 1.0 if h[4] & 1 else -1.0
    return idx, sign


def _hash_embed(text: str, dim: int) -> list[float]:
    vec = np.zeros(dim, dtype=np.float32)
    toks = [t for t in tokens(text) if t not in _STOP and len(t) > 1]
    counts: dict[str, float] = {}
    for t in toks:
        counts[t] = counts.get(t, 0) + 1.0
    for a, b in zip(toks, toks[1:], strict=False):
        counts[f"{a}_{b}"] = counts.get(f"{a}_{b}", 0) + 0.5
    tax = taxonomy()
    for sid, n in tax.find_in_text(text).items():
        counts[f"skill:{sid}"] = counts.get(f"skill:{sid}", 0) + 3.0 * n
        for anc in tax.ancestors(sid):
            counts[f"skill:{anc}"] = counts.get(f"skill:{anc}", 0) + 1.0
    for tok, c in counts.items():
        idx, sign = _bucket(tok, dim)
        vec[idx] += sign * (1.0 + math.log(c))
    norm = float(np.linalg.norm(vec))
    return (vec / norm).tolist() if norm else vec.tolist()


@lru_cache
def _st_model():
    from sentence_transformers import SentenceTransformer  # optional dependency
    return SentenceTransformer("BAAI/bge-m3")


def _fit(vec: list[float], dim: int) -> list[float]:
    v = np.zeros(dim, dtype=np.float32)
    v[: min(dim, len(vec))] = vec[:dim]
    n = float(np.linalg.norm(v))
    return (v / n).tolist() if n else v.tolist()


def _remote(texts: list[str]) -> list[list[float]]:
    """Ask the embedding service (embed/service.py). No fallback to another provider: hash and bge-m3 vectors
    must never be mixed in one column, so a failure is raised and the caller retries (Celery) or reports it."""
    import time

    import httpx
    url = get_settings().embed_url.rstrip("/")
    last: Exception | None = None
    for attempt in range(3):
        try:
            r = httpx.post(f"{url}/embed", json={"texts": texts}, timeout=120)
            r.raise_for_status()
            return r.json()["vectors"]
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"embedding service unavailable: {last}")


@lru_cache(maxsize=4096)
def _remote_one(text: str) -> tuple[float, ...]:
    # Cached: scoring embeds each CV experience once per job (60 jobs per recommendation), the text is the same.
    return tuple(_remote([text])[0])


def embed_many(texts: list[str], batch: int = 16) -> list[list[float]]:
    """Embed many texts (re-embedding, calibration). Uses the service in batches when configured."""
    s = get_settings()
    texts = [(t or "")[:8000] for t in texts]
    if s.embeddings_provider == "bge-m3" and s.embed_url:
        out: list[list[float]] = []
        for i in range(0, len(texts), batch):
            out += [_fit(v, s.embedding_dim) for v in _remote(texts[i:i + batch])]
        return out
    return [embed(t) for t in texts]


def embed(text: str) -> list[float]:
    s = get_settings()
    text = (text or "")[:8000]
    if s.embeddings_provider == "bge-m3":
        if s.embed_url:
            return _fit(list(_remote_one(text)), s.embedding_dim)
        return _fit(_st_model().encode(text, normalize_embeddings=True).tolist(), s.embedding_dim)
    if s.embeddings_provider == "mistral" and s.mistral_api_key:
        import httpx
        r = httpx.post(f"{s.mistral_base_url}/embeddings", timeout=30,
                       headers={"Authorization": f"Bearer {s.mistral_api_key}"},
                       json={"model": "mistral-embed", "input": [text]})
        r.raise_for_status()
        return _fit(r.json()["data"][0]["embedding"], s.embedding_dim)
    return _hash_embed(text, s.embedding_dim)


def cosine(a, b) -> float:
    if a is None or b is None:
        return 0.0
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    return float(a @ b / (na * nb)) if na and nb else 0.0
