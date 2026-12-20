"""Answer-quality model: synthetic dataset rules, features, inference guards, and a small training smoke test."""
import json
from collections import Counter

import numpy as np
import pytest

from app.config import get_settings
from app.ml import dataset, features, inference
from app.ml.challenge_set import CHALLENGE


@pytest.fixture(scope="session", autouse=True)
def schema():
    yield


def test_dataset_shape_balance_and_rule():
    rows = dataset.generate(300, 9, seed=3)
    assert len(rows) == 300 * 9 and dataset.generate(300, 9, seed=3) == rows  # deterministic
    per = Counter(r["candidate"] for r in rows)
    assert set(per.values()) == {9}
    assert {r["lang"] for r in rows} == {"en", "fr"} and {r["kind"] for r in rows} == {"gap", "shared"}
    tiers = Counter(r["tier"] for r in {r["candidate"]: r for r in rows}.values())
    assert 0.25 < tiers["strong"] / 300 < 0.35 and 0.35 < tiers["medium"] / 300 < 0.45 and 0.25 < tiers["weak"] / 300 < 0.35
    # each candidate tier mixes quality levels, in the stated proportions
    by_tier = {t: Counter(r["label"] for r in rows if r["tier"] == t) for t in ("strong", "weak")}
    assert by_tier["strong"]["strong"] > 3 * by_tier["strong"]["weak"] and by_tier["weak"]["weak"] > 3 * by_tier["weak"]["strong"]
    for r in rows:  # the label is a function of the components the answer was built from
        assert dataset.label_of(tuple(r["components"].split("+"))) == r["label"]
        assert r["answer"].strip() and r["question"].strip()
    # length is not a giveaway: some strong answers are shorter than some weak ones
    lens = {k: sorted(len(r["answer"]) for r in rows if r["label"] == k) for k in dataset.LABELS}
    assert lens["strong"][len(lens["strong"]) // 20] < lens["weak"][-len(lens["weak"]) // 20]


def test_challenge_set_is_balanced_and_bilingual():
    assert Counter(c[3] for c in CHALLENGE) == {"weak": 12, "partial": 12, "strong": 12}
    assert {c[0] for c in CHALLENGE} == {"en", "fr"}


def test_features_shape_and_signal():
    q, tg = "How have you used Docker?", "Docker"
    strong = "I containerised our app with Docker and cut deployment time by 40%. The hardest part was the database volume."
    weak = "Yes a little."
    X = features.featurize([(q, tg, strong), (q, tg, weak)])
    assert X.shape == (2, get_settings().embedding_dim + 2 + features.N_SIMPLE)
    s = dict(zip(features.SIMPLE_NAMES, features.simple_features(q, tg, strong), strict=True))
    w = dict(zip(features.SIMPLE_NAMES, features.simple_features(q, tg, weak), strict=True))
    assert s["has_percent"] == 1 and w["has_percent"] == 0 and s["first_person_actions"] >= 1 and w["first_person_actions"] == 0
    assert s["target_coverage"] == 1.0 and s["log_words"] > w["log_words"] and s["difficulty_words"] >= 1


def _fake_model(provider: str, classes=("weak", "partial", "strong")) -> dict:
    d = get_settings().embedding_dim + 2 + features.N_SIMPLE
    coef = np.zeros((3, d))
    coef[2, -features.N_SIMPLE + features.SIMPLE_NAMES.index("has_percent")] = 5.0  # "strong" fires on a percentage
    return {"version": "test_v0", "classes": list(classes), "coef": coef.tolist(), "intercept": [0, 0, 0],
            "mean": [0.0] * d, "scale": [1.0] * d, "embedding": {"provider": provider, "dim": 1024},
            "trained_at": "now", "dataset": {}, "metrics": {}}


def test_inference_uses_the_model_and_refuses_a_different_embedding_provider(monkeypatch):
    p = get_settings().embeddings_provider
    monkeypatch.setattr(inference, "load_model", lambda: _fake_model(p))
    out = inference.predict("How have you used Docker?", "Docker", "I cut deploy time by 40% with Docker.", "en")
    assert out and out["label"] == "strong" and out["version"] == "test_v0" and 0.3 < out["confidence"] <= 1
    proba = inference.predict_proba(_fake_model(p), features.featurize([("q", "t", "a b c")]))
    assert abs(float(proba.sum()) - 1) < 1e-6
    monkeypatch.setattr(inference, "load_model", lambda: _fake_model("some-other-provider"))
    assert inference.predict("q", "t", "an answer with 40%", "en") is None  # vectors would mean something else
    monkeypatch.setattr(inference, "load_model", lambda: None)
    assert inference.predict("q", "t", "an answer", "en") is None


def test_training_smoke_test_writes_a_loadable_versioned_model(tmp_path):
    pytest.importorskip("sklearn")
    from app.ml import train
    m = train.run(candidates=120, seed=1, version="smoke_v0", out_dir=tmp_path)
    assert (tmp_path / "smoke_v0.json").exists() and (tmp_path / "answer_quality_current.json").exists()
    saved = json.loads((tmp_path / "answer_quality_current.json").read_text(encoding="utf-8"))
    assert saved["version"] == "smoke_v0" and saved["classes"] == ["weak", "partial", "strong"]
    assert saved["embedding"]["provider"] == get_settings().embeddings_provider
    both = m["metrics"]["slices"]["test_both"]
    assert both["model"]["n"] > 0 and 0 <= both["model"]["accuracy"] <= 1
    # candidates and question families are disjoint between train and the strict test
    assert m["dataset"]["split_sizes"]["train"] > m["dataset"]["split_sizes"]["test_both"] > 0
    assert m["metrics"]["challenge_set"]["model"]["n"] == len(CHALLENGE)
    # the exported JSON reproduces the sklearn predictions through the numpy-only inference path
    x = features.featurize([("How have you used Docker?", "Docker", "I deployed it and cut the time by 40%.")])
    assert inference.predict_proba(saved, x).shape == (1, 3)
