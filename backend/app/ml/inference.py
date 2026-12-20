"""Inference for the answer-quality model. Never trains. The model is a multinomial logistic regression exported as
plain JSON weights by train.py, so serving needs only numpy (no scikit-learn, no pickle). Returns None when no model
file is installed or the embedding service is down: the ML opinion is an optional second reading and must never block
an evaluation."""
import json
import logging
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..config import get_settings

log =logging.getLogger("tm.ml")
MODEL_DIR = Path(__file__).resolve().parent / "models"
CURRENT = MODEL_DIR / "answer_quality_current.json"


@lru_cache
def load_model() -> dict | None:
    if not CURRENT.exists():
        return None
    return json.loads(CURRENT.read_text(encoding="utf-8"))


def predict_proba(model: dict, x: np.ndarray) -> np.ndarray:
    if model.get("variant") == "compact":  # trained without the answer embedding: keep the last columns only
        x = x[:, x.shape[1] - len(model["mean"]):]
    z = (x - np.asarray(model["mean"])) / np.asarray(model["scale"])
    logits = z @ np.asarray(model["coef"]).T + np.asarray(model["intercept"])
    logits -= logits.max(axis=1, keepdims=True)
    p = np.exp(logits)
    return p / p.sum(axis=1, keepdims=True)


def model_info() -> dict | None:
    m = load_model()
    return {k: m[k] for k in ("version", "trained_at", "dataset", "metrics", "classes")} if m else None


def predict(question: str, target: str, answer: str, lang: str) -> dict | None:
    model = load_model()
    if model is None:
        return None
    # Vectors from another embedding provider mean something else: the model would answer with nonsense. Say nothing.
    if model.get("embedding", {}).get("provider") != get_settings().embeddings_provider:
        return None
    try:
        from .features import featurize
        proba = predict_proba(model, featurize([(question, target, answer)]))[0]
        i = int(proba.argmax())
        return {"label": model["classes"][i], "confidence": round(float(proba[i]), 3), "version": model["version"]}
    except Exception:  # noqa: BLE001
        log.warning("ML opinion unavailable", exc_info=True)
        return None
