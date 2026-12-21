"""AI interview workflow: invite (recruiter) -> start/answer/complete (candidate) -> evaluate -> rate (recruiter)."""
import hashlib
import logging
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit, emailer
from .ai import interview as gen
from .ai import interview_eval as ev_mod
from .ai.guard import redact_pii
from .ai.interview_scoring import apply_interview
from .config import get_settings
from .models import (
    AnswerEvaluation,
    AnswerFeedback,
    Application,
    ConsentRecord,
    Interview,
    InterviewAnswer,
    InterviewQuestion,
    User,
    now,
)
from .services import issue_magic_link, refresh_shortlist

log = logging.getLogger("tm.interview")

INVITE_DAYS = 7
MAX_ANSWER_CHARS = 4000
BLIND_STATUSES = ("new", "shortlisted", "rejected")

_INVITE = {
    "en": ("Short interview for your application: {job}",
           "Hello {name},\n\n{org} would like to know more about your application for \"{job}\". Please answer a few "
           "questions in writing (about 20 minutes, no preparation needed):\n{link}\n\n"
           "The questions are generated from the job requirements; your answers are read by the recruiting team, with "
           "AI assistance only as a first reading. A person makes every decision. Link valid until {date}.\n\nTalentMatch"),
    "fr": ("Court entretien pour votre candidature : {job}",
           "Bonjour {name},\n\n{org} souhaite en savoir plus sur votre candidature pour « {job} ». Merci de répondre par écrit "
           "à quelques questions (environ 20 minutes, sans préparation) :\n{link}\n\n"
           "Les questions sont générées à partir des exigences du poste ; vos réponses sont lues par l'équipe de recrutement, "
           "l'IA n'intervenant qu'en première lecture. Chaque décision est prise par une personne. Lien valable jusqu'au {date}.\n\nTalentMatch"),
}


def _expired(iv: Interview) -> bool:
    return iv.status in ("invited", "started") and iv.expires_at < now()


ABANDON_SECONDS = 90  # no heartbeat from the interview page for this long = the candidate left


def _sync_status(iv: Interview) -> Interview:
    if _expired(iv):
        iv.status = "expired"
    return iv


def left(iv: Interview) -> bool:
    """True when a started interview has had no heartbeat for ABANDON_SECONDS (tab closed, browser crashed...)."""
    from datetime import timedelta
    return iv.status == "started" and iv.last_seen_at is not None and iv.last_seen_at < now() - timedelta(seconds=ABANDON_SECONDS)


def finish(db: Session, iv: Interview, reason: str) -> bool:
    """End a started interview with whatever was answered so far. Returns True when it was ended now (the caller
    then commits and queues the evaluation)."""
    _sync_status(iv)
    if iv.status != "started":
        return False
    iv.status, iv.completed_at, iv.ended_reason = "completed", now(), reason
    db.flush()
    return True


def _current(iv: Interview, question_id: str) -> InterviewQuestion:
    _sync_status(iv)
    if iv.status != "started" or left(iv):
        raise HTTPException(409, "The interview is not open for answers")
    if iv.current_index >= len(iv.questions) or str(iv.questions[iv.current_index].id) != question_id:
        raise HTTPException(409, "This question is closed: the interview moves forward one question at a time")
    return iv.questions[iv.current_index]


# ------------------------------------------------------------------ recruiter side
def invite(db: Session, app: Application, user: User, language: str) -> Interview:
    if language not in ("en", "fr"):
        raise HTTPException(422, "Language must be en or fr")
    if not app.score:
        raise HTTPException(409, "The CV must be scored before an interview can be prepared")
    if app.status in ("withdrawn", "rejected", "hired"):
        raise HTTPException(409, "This application is closed")
    old = db.scalar(select(Interview).where(Interview.application_id == app.id))
    if old and not _sync_status(old).status == "expired":
        raise HTTPException(409, "An interview already exists for this application")
    if old:
        db.delete(old)
        db.flush()
    questions, source = gen.build_questions(app.job.title, app.score.detail, list(app.score.flags or []), language,
                                            app.job.organization_id)
    s = get_settings()
    iv = Interview(application_id=app.id, language=language, invited_by=user.id, question_source=source,
                   model_id=s.llm_model if source == "llm" else "templates",
                   prompt_version=gen.PROMPT_VERSION if source == "llm" else "",
                   expires_at=now() + timedelta(days=INVITE_DAYS))
    for i, q in enumerate(questions, 1):
        iv.questions.append(InterviewQuestion(ordinal=i, **q))
    db.add(iv)
    db.flush()
    audit.log(db, "interview.invited", actor=user, resource=f"application:{app.id}",
              organization_id=app.job.organization_id, payload={"language": language, "questions": len(questions), "source": source})
    subject, body = _INVITE[language]
    emailer.send(app.applicant.email, subject.format(job=app.job.title),
                 body.format(name=app.applicant.full_name or "", job=app.job.title, org=app.job.organization.name,
                             link=f"{s.public_url}/track/{issue_magic_link(app)}/interview",
                             date=iv.expires_at.strftime("%Y-%m-%d")))
    return iv


def blind_active(app: Application) -> bool:
    return bool(app.job.blind_mode and app.status in BLIND_STATUSES)


def recruiter_view(app: Application, iv: Interview | None) -> dict | None:
    if iv is None:
        return None
    _sync_status(iv)
    blind = blind_active(app)
    name = app.applicant.full_name

    def text(t: str) -> str:
        return redact_pii(t or "", name) if blind else (t or "")

    rows = []
    for q in iv.questions:
        a, e = q.answer, (q.answer.evaluation if q.answer else None)
        rows.append({
            "id": str(q.id), "ordinal": q.ordinal, "kind": q.kind, "text": q.text, "target": q.target_label,
            "target_type": q.target_type, "cv_state": q.cv_state,
            "answer": {"id": str(a.id), "text": text(a.text), "input_mode": a.input_mode,
                       "audio": bool(a.audio_key) and not blind, "seconds": a.audio_seconds} if a else None,
            "evaluation": None if e is None else {
                "source": e.source, "correctness": e.correctness, "completeness": e.completeness, "depth": e.depth,
                "practical": e.practical, "level": ev_mod.level(e), "confidence": e.confidence, "needs_review": e.needs_review,
                "flags": e.flags, "evidence": [{**x, "quote": text(x["quote"])} for x in e.evidence],
                "model": e.model_id, "prompt_version": e.prompt_version, "rubric_version": e.rubric_version,
                "ml": {"label": e.ml_label, "confidence": e.ml_confidence, "model_version": e.ml_model_version} if e.ml_label else None,
                "recruiter_rating": e.recruiter_rating, "recruiter_comment": e.recruiter_comment,
                "requirement_status": _engine_status(app, q)}})
    s = app.score
    return {"id": str(iv.id), "status": iv.status, "language": iv.language, "question_source": iv.question_source,
            "invited_at": iv.invited_at.isoformat(), "expires_at": iv.expires_at.isoformat(),
            "completed_at": iv.completed_at.isoformat() if iv.completed_at else None,
            "consent_training": iv.consent_training, "questions": rows, "ended_reason": iv.ended_reason,
            "score": {"total": s.total, "cv_total": s.cv_total, "interview_total": s.interview_total,
                      "weight": (s.detail or {}).get("interview", {}).get("weight")} if s and s.cv_total is not None else None}


def _engine_status(app: Application, q: InterviewQuestion) -> dict | None:
    if q.kind != "gap" or not app.score:
        return None
    rows = app.score.detail.get("requirements" if q.target_type == "requirement" else "skills", [])
    for r in rows:
        key = str(r["id"]) if q.target_type == "requirement" else (r.get("id") or r["label"])
        if key == q.target_id:
            return r.get("interview")
    return None


def rate_answer(db: Session, app: Application, iv: Interview, answer_id: str, user: User, rating: float, comment: str) -> None:
    ans = next((q.answer for q in iv.questions if q.answer and str(q.answer.id) == answer_id), None)
    if ans is None or ans.evaluation is None:
        raise HTTPException(404, "Not found")
    q = ans.question if hasattr(ans, "question") else None
    ev = ans.evaluation
    ev.recruiter_rating, ev.recruiter_comment = round(max(0.0, min(5.0, rating)), 1), comment[:1000]
    ev.recruiter_id, ev.rated_at = user.id, now()
    audit.log(db, "interview.rated", actor=user, resource=f"application:{app.id}", organization_id=app.job.organization_id,
              payload={"answer": answer_id, "rating": ev.recruiter_rating})
    question = next(x for x in iv.questions if x.answer is ans)
    if iv.consent_training:  # only with the candidate's separate consent
        db.add(AnswerFeedback(
            application_id=app.id, candidate_ref=hashlib.sha256(f"{app.applicant_id}".encode()).hexdigest()[:16],
            question_id=question.id, question_text=question.text, answer_text=redact_pii(ans.text, app.applicant.full_name),
            ai_prediction={"source": ev.source, "correctness": ev.correctness, "completeness": ev.completeness,
                           "depth": ev.depth, "level": ev_mod.level(ev), "ml_label": ev.ml_label,
                           "ml_confidence": ev.ml_confidence},
            recruiter_rating=ev.recruiter_rating, job_category=_category(app), language=iv.language,
            model_version=f"{ev.model_id}|{ev.prompt_version}|{ev.rubric_version}|ml:{ev.ml_model_version or '-'}"))
    if app.score:
        apply_interview(app.score, iv)
    db.flush()
    refresh_shortlist(db, app.job, reason="interview_rating")


def _category(app: Application) -> str:
    from .ai.calibration import occupation_family
    return occupation_family(app.job.title) or "other"


# ------------------------------------------------------------------ candidate side
def candidate_view(app: Application, iv: Interview) -> dict:
    """What the candidate sees: only the current question (the next ones stay hidden), and progress."""
    _sync_status(iv)
    done = {q.id for q in iv.questions if q.answer and q.answer.text.strip()}
    cur = None
    if iv.status == "started" and iv.current_index < len(iv.questions):
        q = iv.questions[iv.current_index]
        cur = {"id": str(q.id), "ordinal": q.ordinal, "text": q.text, "answer": q.answer.text if q.answer else "",
               "has_audio": bool(q.answer and q.answer.audio_key)}
    from .ai import speech
    return {"status": iv.status, "language": iv.language, "expires_at": iv.expires_at.isoformat(),
            "job": {"title": app.job.title, "organization": app.job.organization.name},
            "consent_interview": iv.consent_interview, "consent_training": iv.consent_training,
            "question": cur, "index": iv.current_index, "ended_reason": iv.ended_reason,
            "voice_available": speech.available(), "max_seconds": get_settings().stt_max_seconds,
            "answered": len(done), "total": len(iv.questions)}


def start(db: Session, app: Application, iv: Interview, consent_interview: bool, consent_training: bool) -> None:
    _sync_status(iv)
    if iv.status == "expired":
        raise HTTPException(410, "This interview link has expired")
    if iv.status not in ("invited", "started"):
        raise HTTPException(409, "This interview is already finished")
    if not consent_interview:
        raise HTTPException(422, "You must agree to the interview terms to start")
    iv.consent_interview, iv.consent_training = True, bool(consent_training)
    if iv.status == "invited":
        iv.status, iv.started_at = "started", now()
    iv.last_seen_at = now()
    for type_, granted in (("interview", True), ("interview_training", bool(consent_training))):
        db.add(ConsentRecord(applicant_id=app.applicant_id, type=type_, notice_version=get_settings().notice_version,
                             granted=granted))


def ping(db: Session, iv: Interview) -> None:
    """Heartbeat from the open interview page."""
    _sync_status(iv)
    if iv.status == "started" and not left(iv):
        iv.last_seen_at = now()
        db.flush()


def save_answer(db: Session, iv: Interview, question_id: str, text: str) -> None:
    """Autosave of the current question's text (typed, or a transcript the candidate corrected)."""
    q = _current(iv, question_id)
    text = (text or "").strip()[:MAX_ANSWER_CHARS]
    if q.answer:
        q.answer.text = text
    else:
        q.answer = InterviewAnswer(text=text)
    iv.last_seen_at = now()
    db.flush()


def save_voice_answer(db: Session, iv: Interview, question_id: str, data: bytes, mime: str, seconds: float | None) -> str:
    """Store the recording privately, transcribe it, and make the transcript the answer. Returns the transcript."""
    from . import storage
    from .ai import speech
    q = _current(iv, question_id)
    if not data:
        raise HTTPException(422, "The recording is empty")
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "The recording is too long")
    text = speech.transcribe(data, mime, iv.language)[:MAX_ANSWER_CHARS]
    ext = "ogg" if "ogg" in mime else "mp4" if "mp4" in mime else "webm"
    key = f"interview-audio/{iv.id}/{q.id}.{ext}"
    storage.put(key, data)
    if not q.answer:
        q.answer = InterviewAnswer(text="")
    a = q.answer
    if a.audio_key and a.audio_key != key:
        try:
            storage.delete(a.audio_key)
        except Exception:  # noqa: BLE001
            pass
    a.text, a.input_mode, a.audio_key, a.audio_mime = text, "voice", key, mime.split(";")[0][:60]
    a.audio_seconds = round(float(seconds), 1) if seconds else None
    iv.last_seen_at = now()
    db.flush()
    return text


def next_question(db: Session, iv: Interview, question_id: str, text: str) -> bool:
    """Save the current answer (empty = skipped) and move on. Returns True when that was the last question
    (the interview is then finished and must be evaluated)."""
    save_answer(db, iv, question_id, text)
    iv.current_index += 1
    if iv.current_index >= len(iv.questions):
        return finish(db, iv, "submitted")
    db.flush()
    return False


def delete_audio(db: Session, app: Application) -> int:
    """Remove the stored recordings of an application's interview (called before the application is erased)."""
    from . import storage
    iv = db.scalar(select(Interview).where(Interview.application_id == app.id))
    n = 0
    for q in (iv.questions if iv else []):
        if q.answer and q.answer.audio_key:
            try:
                storage.delete(q.answer.audio_key)
                n += 1
            except Exception:  # noqa: BLE001
                log.exception("could not delete %s", q.answer.audio_key)
    return n


def complete(db: Session, iv: Interview) -> None:
    _sync_status(iv)
    if iv.status == "expired":
        raise HTTPException(410, "This interview link has expired")
    if iv.status != "started":
        raise HTTPException(409, "The interview is not in progress")
    if not any(q.answer and q.answer.text.strip() for q in iv.questions):
        raise HTTPException(422, "Please answer at least one question")
    iv.status, iv.completed_at = "completed", now()
    db.flush()


# ------------------------------------------------------------------ evaluation (Celery task body)
def evaluate_interview(db: Session, interview_id) -> dict:
    iv = db.get(Interview, interview_id)
    if iv is None or iv.status not in ("completed", "evaluated"):
        return {"skipped": True}
    app = db.get(Application, iv.application_id)
    items = [{"id": str(q.id), "question": q.text, "label": q.target_label, "kind": q.kind,
              "answer": q.answer.text if q.answer else ""} for q in iv.questions]
    results = ev_mod.evaluate(items, iv.language, app.applicant.full_name, app.job.organization_id)
    from .ml import predict  # optional second opinion; returns None when no trained model is installed
    for q, res in zip(iv.questions, results, strict=True):
        if q.answer is None:
            q.answer = InterviewAnswer(text="")
            db.flush()
        e = q.answer.evaluation or AnswerEvaluation(answer_id=q.answer.id)
        old_rating = (e.recruiter_rating, e.recruiter_comment, e.recruiter_id, e.rated_at)  # keep human ratings on re-run
        for k in ("correctness", "completeness", "depth", "practical", "evidence", "confidence", "needs_review", "flags",
                  "source", "model_id", "prompt_version", "rubric_version"):
            setattr(e, k, res[k])
        opinion = predict(q.text, q.target_label, q.answer.text, iv.language) if "no_answer" not in res["flags"] else None
        e.ml_label, e.ml_confidence, e.ml_model_version = (opinion["label"], opinion["confidence"], opinion["version"]) if opinion else ("", None, "")
        e.recruiter_rating, e.recruiter_comment, e.recruiter_id, e.rated_at = old_rating
        if q.answer.evaluation is None:
            q.answer.evaluation = e
            db.add(e)
    iv.status = "evaluated"
    db.flush()
    summary = apply_interview(app.score, iv) if app.score else {}
    audit.log(db, "interview.evaluated", actor_label="system", resource=f"application:{app.id}",
              organization_id=app.job.organization_id, payload=summary)
    refresh_shortlist(db, app.job, reason="interview")
    owner = db.get(User, iv.invited_by) if iv.invited_by else None
    if owner:
        emailer.send(owner.email, f"Entretien terminé / interview completed: {app.job.title}",
                     f"{get_settings().public_url}/recruiter/applications/{app.id}")
    return summary
