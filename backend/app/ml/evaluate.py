"""Metrics and comparisons for the answer-quality model.

All numbers are computed on data the model never saw (held-out candidates AND/OR held-out question families).
Comparators on the same answers: majority class, simple-features-only model, the rule-based rater (free, no LLM)
and, when an LLM is configured, the LLM rubric of the product (ai/interview_eval.py)."""
import random
from types import SimpleNamespace

from ..ai import interview_eval as ev_mod
from .dataset import LABELS


def level_of(c: float, comp: float, d: float) -> str:
    """Same thresholds as the product (interview_eval.level) applied to a rubric's three 0..5 numbers."""
    return ev_mod.level(SimpleNamespace(correctness=c, completeness=comp, depth=d, recruiter_rating=None, flags=[]))


def metrics(y_true: list[str], y_pred: list[str], seed: int = 0) -> dict:
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
    n = len(y_true)
    if n == 0:
        return {"n": 0}
    acc = accuracy_score(y_true, y_pred)
    rng = random.Random(seed)
    idx = list(range(n))
    boots = []
    for _ in range(500):  # bootstrap 95% interval: how much the score could move with a different test sample
        s = [rng.choice(idx) for _ in idx]
        boots.append(accuracy_score([y_true[i] for i in s], [y_pred[i] for i in s]))
    boots.sort()
    return {"n": n, "accuracy": round(acc, 4), "accuracy_ci95": [round(boots[12], 4), round(boots[487], 4)],
            "macro_f1": round(f1_score(y_true, y_pred, labels=list(LABELS), average="macro", zero_division=0), 4),
            "confusion": confusion_matrix(y_true, y_pred, labels=list(LABELS)).tolist(), "labels": list(LABELS)}


def rules_predict(items: list[tuple[str, str, str]], lang: list[str]) -> list[str]:
    """The product's rule-based rater (used when no LLM is available), turned into weak/partial/strong."""
    out = []
    for (q, target, a), lg in zip(items, lang, strict=True):
        r = ev_mod.evaluate([{"id": "x", "question": q, "label": target, "answer": a}], lang=lg, use_llm=False)[0]
        out.append(level_of(r["correctness"], r["completeness"], r["depth"]))
    return out


def llm_predict(items: list[tuple[str, str, str]], lang: list[str], batch: int = 8) -> list[str | None]:
    """The product's LLM rubric. None where the LLM did not answer (not counted, never faked)."""
    out: list[str | None] = []
    for i in range(0, len(items), batch):
        chunk = list(zip(items[i:i + batch], lang[i:i + batch], strict=True))
        for lg in {lg for _, lg in chunk}:
            part = [(j, it) for j, (it, l2) in enumerate(chunk) if l2 == lg]
            res = ev_mod.evaluate([{"id": str(j), "question": q, "label": t, "answer": a} for j, (q, t, a) in part], lang=lg)
            got = {j: r for (j, _), r in zip(part, res, strict=True)}
            for j in range(len(chunk)):
                if j in got:
                    r = got[j]
                    out.append(level_of(r["correctness"], r["completeness"], r["depth"]) if r["source"] == "llm" else None)
    return out


def paired(y_true, pred_a, pred_b):
    """Accuracy of the model (a) and the LLM rubric (b) on the answers both of them rated."""
    rows = [(t, a, b) for t, a, b in zip(y_true, pred_a, pred_b, strict=True) if a is not None and b is not None]
    if not rows:
        return {"n": 0}
    return {"n": len(rows), "model": round(sum(t == a for t, a, _ in rows) / len(rows), 4),
            "llm": round(sum(t == b for t, _, b in rows) / len(rows), 4)}


def feedback_metrics(db) -> dict:
    """Real data: recruiter ratings stored with the candidate's consent (AnswerFeedback). Compares the trained model and the
    stored AI level against the recruiter. Meaningful only with enough rows; the count is always reported."""
    from sqlalchemy import select

    from ..models import AnswerFeedback
    from . import inference
    rows = db.scalars(select(AnswerFeedback)).all()
    truth = [("weak" if r.recruiter_rating < ev_mod.WEAK_BELOW else "strong" if r.recruiter_rating >= ev_mod.STRONG_FROM else "partial")
             for r in rows]
    out = {"n": len(rows), "note": "recruiter rating mapped with the product thresholds (weak < 2.0, strong >= 3.5)"}
    if len(rows) < 5:
        out["message"] = "Fewer than 5 rated answers: nothing meaningful to measure yet."
        return out
    ai = [(r.ai_prediction or {}).get("level") for r in rows]
    out["ai_rubric"] = metrics(truth, [a if a in LABELS else "partial" for a in ai])
    ml = []
    for r in rows:
        p = inference.predict(r.question_text, "", r.answer_text, r.language)
        ml.append(p["label"] if p else "partial")
    out["ml_model"] = metrics(truth, ml)
    return out

