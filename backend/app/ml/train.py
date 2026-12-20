"""Train the answer-quality model (offline, one command): `tm train-answer-model`.

Never runs while the app serves applications. Output: a versioned JSON file (weights + metrics + dataset description)
in app/ml/models/, plus `answer_quality_current.json` which the backend loads at inference (numpy only).

Split: candidates AND question families are held out separately, so the headline test measures answers from
candidates the model never saw to questions from families it never saw:
    train            = unseen nothing  (train candidates, train families)
    test_new_people  = new candidates, known families
    test_new_topics  = known candidates, new families
    test_both        = new candidates AND new families   <- the strict headline
Labels are synthetic (see dataset.py): the numbers say "the pipeline works", not "X% accurate on real candidates".
"""
import json
import random
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ..config import get_settings
from . import evaluate as E
from .challenge_set import CHALLENGE
from .dataset import FAMILIES, LABELS, generate
from .features import N_SIMPLE, SIMPLE_NAMES, featurize

MODEL_DIR = Path(__file__).resolve().parent / "models"
C_GRID = (0.003, 0.01, 0.03, 0.1, 0.3, 1.0)


def _featurize_all(items, chunk=400):
    out = []
    for i in range(0, len(items), chunk):
        out.append(featurize(items[i:i + chunk]))
        print(f"  features {min(i + chunk, len(items))}/{len(items)}", flush=True)
    return np.vstack(out)


def _split(rows, seed):
    rng = random.Random(seed + 1)
    cands = sorted({r["candidate"] for r in rows})
    test_c = set(rng.sample(cands, len(cands) // 5))
    test_f = set(rng.sample(FAMILIES, max(2, len(FAMILIES) // 4)))
    idx = {"train": [], "test_new_people": [], "test_new_topics": [], "test_both": []}
    for i, r in enumerate(rows):
        c, f = r["candidate"] in test_c, r["family"] in test_f
        idx["test_both" if c and f else "test_new_people" if c else "test_new_topics" if f else "train"].append(i)
    return idx, sorted(test_f), len(test_c)


def _pick_variant(Z, y, fam, cols_compact):
    """Choose (variant, C) by cross-validation grouped by question family: which setting best handles unseen topics.
    'full' = answer embedding + cosines + simple features; 'compact' = cosines + simple features only."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold
    best = ("full", C_GRID[0], -1.0)
    for variant in ("full", "compact"):
        Zv = Z if variant == "full" else Z[:, cols_compact]
        for c in C_GRID:
            accs = []
            for a, b in GroupKFold(n_splits=3).split(Zv, y, fam):
                m = LogisticRegression(C=c, max_iter=3000, class_weight="balanced").fit(Zv[a], y[a])
                accs.append(float((m.predict(Zv[b]) == y[b]).mean()))
            if np.mean(accs) > best[2]:
                best = (variant, c, float(np.mean(accs)))
    return best


def run(candidates: int = 1000, seed: int = 7, version: str = "answer_quality_v1", llm_sample: int = 0,
        out_dir: Path = MODEL_DIR, write: bool = True) -> dict:
    from sklearn.dummy import DummyClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    t0 = time.time()
    s = get_settings()
    rows = generate(candidates, 9, seed)
    print(f"dataset: {len(rows)} answers from {candidates} candidates; embeddings: {s.embeddings_provider}", flush=True)
    items = [(r["question"], r["target"], r["answer"]) for r in rows]
    X = _featurize_all(items)
    y = np.asarray([r["label"] for r in rows])
    groups = np.asarray([r["candidate"] for r in rows])
    idx, test_fams, n_test_c = _split(rows, seed)
    tr = np.asarray(idx["train"])

    scaler = StandardScaler().fit(X[tr])
    Z = scaler.transform(X)
    simple_cols = np.arange(X.shape[1] - N_SIMPLE - 2, X.shape[1])  # 2 cosines + simple features
    fam = np.asarray([r["family"] for r in rows])
    variant, C, cv_acc = _pick_variant(Z[tr], y[tr], fam[tr], simple_cols)
    cols = np.arange(X.shape[1]) if variant == "full" else simple_cols
    print(f"  chosen: {variant} features, C={C}, family-grouped CV accuracy {cv_acc:.3f}", flush=True)
    clf = LogisticRegression(C=C, max_iter=5000, class_weight="balanced").fit(Z[tr][:, cols], y[tr])
    classes = list(clf.classes_)
    order = [classes.index(c) for c in LABELS]  # export in the fixed weak, partial, strong order
    simple = LogisticRegression(C=1.0, max_iter=5000, class_weight="balanced").fit(Z[tr][:, simple_cols], y[tr])
    major = DummyClassifier(strategy="most_frequent").fit(Z[tr], y[tr])

    report: dict = {"slices": {}}
    for name in ("train", "test_new_people", "test_new_topics", "test_both"):
        ii = np.asarray(idx[name])
        yt = y[ii].tolist()
        entry = {"model": E.metrics(yt, clf.predict(Z[ii][:, cols]).tolist()),
                 "simple_features_only": E.metrics(yt, simple.predict(Z[ii][:, simple_cols]).tolist()),
                 "majority_class": E.metrics(yt, major.predict(Z[ii]).tolist())}
        if name != "train":
            lang = [rows[i]["lang"] for i in ii]
            entry["rule_based_rater"] = E.metrics(yt, E.rules_predict([items[i] for i in ii], lang))
        report["slices"][name] = entry
        print(f"  {name}: n={len(ii)} acc={entry['model']['accuracy']} f1={entry['model']['macro_f1']}", flush=True)

    # hand-written challenge set (not produced by the generator)
    ch_items = [(f"How have you used {sk}?" if lg == "en" else f"Comment avez-vous utilisé {sk} ?", sk, a) for lg, sk, a, _ in CHALLENGE]
    ch_y = [lab for *_, lab in CHALLENGE]
    ch_lang = [lg for lg, *_ in CHALLENGE]
    ch_pred = clf.predict(scaler.transform(featurize(ch_items))[:, cols]).tolist()
    report["challenge_set"] = {"model": E.metrics(ch_y, ch_pred), "rule_based_rater": E.metrics(ch_y, E.rules_predict(ch_items, ch_lang)),
                               "note": "36 hand-written answers, not from the generator; labelled by the developer"}

    # the product's LLM rubric on the same answers (sample of the strict test + the challenge set)
    if llm_sample:
        both = idx["test_both"]
        pick = random.Random(seed).sample(both, min(llm_sample, len(both)))
        lt = [items[i] for i in pick] + ch_items
        ly = [y[i] for i in pick] + ch_y
        lg = [rows[i]["lang"] for i in pick] + ch_lang
        llm = E.llm_predict(lt, lg)
        mine = clf.predict(scaler.transform(np.vstack([X[pick], featurize(ch_items)]))[:, cols]).tolist()
        n1 = len(pick)
        report["llm_comparison"] = {
            "llm_model": s.llm_model, "answers_sent": len(lt),
            "answers_rated_by_llm": sum(p is not None for p in llm),
            "strict_test_sample": E.paired(ly[:n1], mine[:n1], llm[:n1]),
            "challenge_set": E.paired(ly[n1:], mine[n1:], llm[n1:])}

    coef = clf.coef_[order]
    model = {
        "version": version, "trained_at": datetime.now(UTC).isoformat(timespec="seconds"), "classes": list(LABELS),
        "algorithm": "multinomial logistic regression (scikit-learn), standardised features, class-balanced, variant and C chosen by cross-validation grouped by question family",
        "C": C, "variant": variant, "cv_accuracy_by_family": round(cv_acc, 4),
        "embedding": {"provider": s.embeddings_provider, "dim": s.embedding_dim},
        "features": {"embedding_of_answer": s.embedding_dim if variant == "full" else 0, "cosines": ["answer~question", "answer~target"], "simple": SIMPLE_NAMES},
        "dataset": {"kind": "synthetic (labels follow a fixed rule, see ml/dataset.py)", "candidates": candidates, "answers": len(rows),
                    "seed": seed, "languages": ["en", "fr"], "families": FAMILIES, "held_out_families": test_fams,
                    "held_out_candidates": n_test_c,
                    "label_counts": {k: int((y == k).sum()) for k in LABELS},
                    "split_sizes": {k: len(v) for k, v in idx.items()}},
        "metrics": {"headline": "test_both (new candidates AND new question families)", **report},
        "coef": coef.tolist(), "intercept": clf.intercept_[order].tolist(),
        "mean": scaler.mean_[cols].tolist(), "scale": scaler.scale_[cols].tolist(),
        "caveat": "Synthetic labels: this measures the pipeline, not accuracy on real candidates. Real accuracy needs "
                  "recruiter-rated real interviews (tm eval-answer-model --from-feedback).",
        "seconds": round(time.time() - t0),
    }
    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{version}.json"
        path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
        shutil.copyfile(path, out_dir / "answer_quality_current.json")
        print(f"saved {path} (and answer_quality_current.json)", flush=True)
    return model
