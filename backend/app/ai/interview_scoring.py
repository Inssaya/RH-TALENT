"""Combine CV evidence and interview evidence: requirement rule engine + capped hybrid score.

Principles (from the plan, decided with the product owner):
- An interview can only ADD credit or raise a flag. It never lowers the credit the CV earned, and it never rejects.
- Requirement-level credit enters only through `combine()`. The interview sub-score is built from the shared
  questions and answer depth, so the same evidence is not counted twice.
- The interview weight is capped (INTERVIEW_WEIGHT_CAP) and shrinks with unanswered questions and low confidence.
- Re-applying is idempotent: the CV-only baseline is kept in `detail["cv_baseline"]` and always restarted from.
"""
import copy

from .interview_eval import level, mean_rating

INTERVIEW_WEIGHT_CAP = 0.20
CREDITS = {"verified": 1.0, "needs_review": 1.0, "practical_supported": 0.85, "practical_claimed": 0.50,
           "knowledge_only": 0.40}
CV_CREDIT = {"satisfied": 1.0, "partial": 0.5, "absent": 0.0}


def combine(cv_state: str, interview_level: str, practical: bool, cv_credit: float) -> tuple[str, float]:
    """cv_state: strong | listed (mentioned without context) | missing. interview_level: none|weak|partial|strong.
    Returns (status, credit) where credit = max(cv_credit, engine credit), except 'needs_review' keeps the CV credit."""
    lvl = interview_level
    if cv_state == "strong":
        status = "needs_review" if lvl == "weak" else "verified" if lvl in ("strong", "partial") else "cv_only"
    elif cv_state == "listed":
        status = ("practical_supported" if practical else "knowledge_only") if lvl == "strong" else \
                 "needs_review" if lvl == "weak" else "unclear"
    else:  # missing
        status = ("practical_claimed" if practical else "knowledge_only") if lvl == "strong" else "unknown"
    credit = CREDITS.get(status)
    return status, (cv_credit if credit is None or status == "needs_review" else max(cv_credit, credit))


def apply_interview(score, interview) -> dict:
    """Update `score` (a models.Score) in place from an evaluated interview. Returns a short summary."""
    detail = copy.deepcopy(score.detail)
    base = detail.setdefault("cv_baseline", {
        "total": score.total if score.cv_total is None else score.cv_total, "subscores": dict(score.subscores),
        "skills": [r["match"] for r in detail.get("skills", [])],
        "requirements": [r["status"] for r in detail.get("requirements", [])]})
    for r, m in zip(detail.get("skills", []), base["skills"], strict=False):
        r["match"] = m
        r.pop("interview", None)
    reqs, skills = detail.get("requirements", []), detail.get("skills", [])
    for r in reqs:
        r.pop("interview", None)

    answered = []  # (question, evaluation)
    for q in interview.questions:
        ev = q.answer.evaluation if q.answer else None
        if ev is not None:
            answered.append((q, ev))
    for q, ev in answered:
        if q.kind != "gap":
            continue
        lvl, practical = level(ev), bool(ev.practical)
        if q.target_type == "requirement":
            row = next((r for r in reqs if str(r["id"]) == q.target_id), None)
            if row:
                st, credit = combine("listed" if row["status"] == "partial" else "missing" if row["status"] == "absent" else "strong",
                                     lvl, practical, CV_CREDIT[row["status"]])
                row["interview"] = {"status": st, "credit": credit, "level": lvl}
        elif q.target_type == "skill":
            row = next((r for r in skills if (r.get("id") or r["label"]) == q.target_id), None)
            if row:
                st, credit = combine("listed" if row["how"] == "no_context" else "missing" if row["match"] < 0.5 else "strong",
                                     lvl, practical, row["match"])
                row["interview"] = {"status": st, "credit": credit, "level": lvl}
                row["match"] = max(row["match"], credit)

    sub = dict(base["subscores"])
    if skills:
        num = sum((2.0 if r["kind"] == "required" else 1.0) * r["match"] for r in skills)
        den = sum(2.0 if r["kind"] == "required" else 1.0 for r in skills)
        sub["skills"] = num / den if den else 1.0
    if reqs:
        sub["requirements"] = sum(r.get("interview", {}).get("credit", CV_CREDIT[r["status"]]) for r in reqs) / len(reqs)
    weights = detail.get("weights") or {}
    cv_total = round(100 * sum(weights[k] * sub[k] for k in weights if k in sub), 2) if weights else base["total"]

    shared = [mean_rating(ev) / 5 for q, ev in answered if q.kind == "shared" and "no_answer" not in (ev.flags or [])]
    depth = [ev.depth / 5 for _, ev in answered if "no_answer" not in (ev.flags or [])]
    parts = [sum(shared) / len(shared)] if shared else []
    parts += [sum(depth) / len(depth)] if depth else []
    interview_sub = sum(parts) / len(parts) if parts else 0.0
    total_q = len(interview.questions) or 1
    real = [ev for _, ev in answered if "no_answer" not in (ev.flags or [])]
    share = len(real) / total_q
    conf = min(1.0, max(0.5, sum(ev.confidence for ev in real) / len(real))) if real else 0.5
    w = round(INTERVIEW_WEIGHT_CAP * share * conf, 4) if real else 0.0

    score.cv_total = cv_total
    score.interview_total = round(100 * interview_sub, 2) if real else None
    # The interview only adds: a weak or missing interview must never pull the total under what the CV (plus any
    # credit earned in the interview) already gives.
    score.total = round(max(cv_total, (1 - w) * cv_total + w * 100 * interview_sub), 2)
    score.subscores = {k: round(v, 4) for k, v in sub.items()}
    detail["interview"] = {"weight": w, "weight_cap": INTERVIEW_WEIGHT_CAP, "sub": round(interview_sub, 4),
                           "answered": len(real), "questions": len(interview.questions), "language": interview.language}
    score.detail = detail
    flags = [f for f in (score.flags or []) if f not in ("interview_evaluated", "interview_needs_review")]
    flags.append("interview_evaluated")
    if any(ev.needs_review and ev.recruiter_rating is None for _, ev in answered):
        flags.append("interview_needs_review")
    score.flags = flags
    return {"cv_total": cv_total, "interview_total": score.interview_total, "total": score.total, "weight": w}
