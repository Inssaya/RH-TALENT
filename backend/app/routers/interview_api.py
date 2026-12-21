"""Candidate-side interview routes, mounted twice with the same behaviour: under the private tracking link
(/public/track/{token}/interview/...) and in the signed-in candidate space (/candidate/applications/{id}/interview/...).

One question at a time; leaving the page ends the interview (beacon on page exit + heartbeat timeout)."""
from typing import Callable

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Application, Interview


class StartIn(BaseModel):
    consent_interview: bool
    consent_training: bool = False


class AnswerIn(BaseModel):
    question_id: str
    text: str = ""


def interview_of(db: Session, app: Application) -> Interview:
    iv = db.scalar(select(Interview).where(Interview.application_id == app.id))
    if iv is None:
        raise HTTPException(404, "There is no interview for this application")
    return iv


def _ended(db: Session, iv: Interview) -> None:
    """Commit, then queue the rating of an interview that has just ended."""
    from ..tasks import enqueue, evaluate_interview
    db.commit()  # the worker must see the finished interview
    enqueue(evaluate_interview, str(iv.id))


def _settle(db: Session, iv: Interview) -> None:
    """An interview whose page went silent (closed tab, crash) is ended with what was answered."""
    from .. import interview_service as svc
    if svc.left(iv) and svc.finish(db, iv, "left"):
        _ended(db, iv)


def mount(router: APIRouter, prefix: str, resolve: Callable) -> None:
    from .. import interview_service as svc
    from ..ai.speech import SpeechUnavailable

    @router.get(prefix)
    def view(app: Application = Depends(resolve), db: Session = Depends(get_db)):
        iv = interview_of(db, app)
        _settle(db, iv)
        return svc.candidate_view(app, iv)

    @router.post(f"{prefix}/start")
    def start(body: StartIn, app: Application = Depends(resolve), db: Session = Depends(get_db)):
        iv = interview_of(db, app)
        _settle(db, iv)
        svc.start(db, app, iv, body.consent_interview, body.consent_training)
        db.commit()
        return svc.candidate_view(app, iv)

    @router.post(f"{prefix}/ping")
    def ping(app: Application = Depends(resolve), db: Session = Depends(get_db)):
        iv = interview_of(db, app)
        _settle(db, iv)
        svc.ping(db, iv)
        db.commit()
        return {"status": iv.status}

    @router.post(f"{prefix}/answer")
    def answer(body: AnswerIn, app: Application = Depends(resolve), db: Session = Depends(get_db)):
        iv = interview_of(db, app)
        _settle(db, iv)
        svc.save_answer(db, iv, body.question_id, body.text)
        db.commit()
        return {"ok": True}

    @router.post(f"{prefix}/voice")
    async def voice(question_id: str = Form(...), seconds: float | None = Form(None), file: UploadFile = File(...),
                    app: Application = Depends(resolve), db: Session = Depends(get_db)):
        iv = interview_of(db, app)
        _settle(db, iv)
        data = await file.read(25 * 1024 * 1024 + 1)
        try:
            text = svc.save_voice_answer(db, iv, question_id, data, file.content_type or "audio/webm", seconds)
        except SpeechUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        db.commit()
        return {"text": text}

    @router.post(f"{prefix}/next")
    def next_(body: AnswerIn, app: Application = Depends(resolve), db: Session = Depends(get_db)):
        iv = interview_of(db, app)
        _settle(db, iv)
        if svc.next_question(db, iv, body.question_id, body.text):
            _ended(db, iv)
        else:
            db.commit()
        return svc.candidate_view(app, iv)

    @router.post(f"{prefix}/leave")
    def leave(app: Application = Depends(resolve), db: Session = Depends(get_db)):
        """Called by the page when the candidate leaves (navigator.sendBeacon): the interview ends."""
        iv = interview_of(db, app)
        if svc.finish(db, iv, "left"):
            _ended(db, iv)
        return {"status": iv.status}
