"""AI interview, end to end on a real database: invite -> candidate answers -> evaluation -> recruiter rating."""
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import emailer
from app.db import session_factory
from app.main import app
from app.models import AnswerFeedback, Application, Interview, InterviewAnswer

from .conftest import CV_YOUSSEF, apply, published_job, register

STRONG = ("I built and deployed a machine learning pipeline in Python for churn prediction. I trained models with "
          "scikit-learn, tracked experiments, wrote the SQL feature queries on PostgreSQL and shipped the model behind a "
          "FastAPI endpoint in Docker, which cut manual reporting time by 40% in 2024 for the finance team.")


def u():
    return uuid.uuid4().hex[:8]


def setup_application(client):
    register(client, f"recruiter-{u()}@acme.example.org")
    job = published_job(client)
    token = apply(client, job["slug"], CV_YOUSSEF, f"youssef-{u()}@example.com", "Youssef El Amrani")
    sl = client.get(f"/api/jobs/{job['id']}/shortlist").json()
    return job, token, (sl["members"] + sl["below"])[0]["id"]


def run_interview(client, anon, token, app_id, answers, consent_training=True, lang="en"):
    r = client.post(f"/api/applications/{app_id}/interview/invite", json={"language": lang})
    assert r.status_code == 200, r.text
    mail = [m for m in emailer.outbox if f"/track/{token}/interview" in m["body"]]
    assert mail, "the invitation links to the interview page of the candidate's tracking link"
    view = anon.get(f"/api/public/track/{token}/interview").json()
    assert view["status"] == "invited" and view["total"] >= 3
    assert anon.post(f"/api/public/track/{token}/interview/start", json={"consent_interview": False}).status_code == 422
    assert anon.post(f"/api/public/track/{token}/interview/start",
                     json={"consent_interview": True, "consent_training": consent_training}).status_code == 200
    # one question at a time: only the current question is ever shown; "next" saves it and moves on
    texts = list(answers)
    cur = anon.get(f"/api/public/track/{token}/interview").json()
    while cur["status"] == "started":
        q = cur["question"]
        assert q and q["ordinal"] == cur["index"] + 1
        r = anon.post(f"/api/public/track/{token}/interview/next", json={"question_id": q["id"], "text": texts.pop(0) if texts else ""})
        assert r.status_code == 200, r.text
        cur = r.json()
    assert cur["status"] in ("completed", "evaluated") and cur["ended_reason"] == "submitted"
    return view


def test_interview_flow_hybrid_score_rating_feedback_and_erasure(client):
    anon = TestClient(app)
    job, token, app_id = setup_application(client)
    before = client.get(f"/api/applications/{app_id}").json()
    cv_only = before["detail"]["requirements"][0]["status"]

    assert client.post(f"/api/applications/{app_id}/interview/invite", json={"language": "de"}).status_code == 422
    run_interview(client, anon, token, app_id, [STRONG] * 12)
    assert client.post(f"/api/applications/{app_id}/interview/invite", json={"language": "en"}).status_code == 409  # one at a time

    iv = client.get(f"/api/applications/{app_id}/interview").json()["interview"]
    assert iv["status"] == "evaluated" and iv["question_source"] == "template"
    answered = [q for q in iv["questions"] if q["answer"]]
    assert answered and all(q["evaluation"]["source"] == "rules" and q["evaluation"]["needs_review"] for q in answered)

    detail = client.get(f"/api/applications/{app_id}").json()
    s = iv["score"]
    assert s["cv_total"] is not None and 0 < s["weight"] <= 0.20  # capped
    blend = (1 - s["weight"]) * s["cv_total"] + s["weight"] * s["interview_total"]
    assert s["total"] <= 100 and abs(s["total"] - max(s["cv_total"], blend)) < 0.02
    assert "interview_evaluated" in detail["flags"] and detail["detail"]["requirements"][0]["status"] == cv_only
    gap_rows = [r for r in detail["detail"]["requirements"] + detail["detail"]["skills"] if r.get("interview")]
    assert gap_rows and all(r["interview"]["credit"] >= 0 for r in gap_rows)

    # recruiter confirms/corrects one answer; with consent, a feedback record is written
    answer_id = answered[0]["answer"]["id"]
    r = client.post(f"/api/applications/{app_id}/interview/answers/{answer_id}/rating", json={"rating": 4.5, "comment": "solid"})
    assert r.status_code == 200
    rated = next(q for q in r.json()["interview"]["questions"] if q["answer"] and q["answer"]["id"] == answer_id)
    assert rated["evaluation"]["recruiter_rating"] == 4.5 and rated["evaluation"]["level"] == "strong"
    with session_factory()() as db:
        fb = db.scalars(select(AnswerFeedback).where(AnswerFeedback.application_id == uuid.UUID(app_id))).all()
        assert len(fb) == 1 and fb[0].recruiter_rating == 4.5 and "rules" in fb[0].model_version
        assert "Youssef" not in fb[0].answer_text and fb[0].candidate_ref and fb[0].language == "en"

    # erasure removes the interview, the answers and the training record
    assert anon.post(f"/api/public/track/{token}/erase").status_code == 200
    with session_factory()() as db:
        assert db.scalar(select(func.count()).select_from(Interview).where(Interview.application_id == uuid.UUID(app_id))) == 0
        assert db.scalar(select(func.count()).select_from(AnswerFeedback).where(AnswerFeedback.application_id == uuid.UUID(app_id))) == 0
        assert db.get(Application, uuid.UUID(app_id)) is None


def test_no_training_record_without_consent_and_unanswered_questions_do_not_penalise(client):
    anon = TestClient(app)
    job, token, app_id = setup_application(client)
    cv_total = client.get(f"/api/applications/{app_id}").json()["score"]
    run_interview(client, anon, token, app_id, [STRONG], consent_training=False, lang="fr")  # 1 answer, rest skipped
    iv = client.get(f"/api/applications/{app_id}/interview").json()["interview"]
    assert iv["language"] == "fr" and any("Décrivez" in q["text"] or "Parlez" in q["text"] for q in iv["questions"])
    assert iv["score"]["weight"] <= 0.20 * 1 / len(iv["questions"]) + 1e-6  # weight shrinks with unanswered questions
    ans = next(q for q in iv["questions"] if q["answer"])
    client.post(f"/api/applications/{app_id}/interview/answers/{ans['answer']['id']}/rating", json={"rating": 1})
    with session_factory()() as db:
        assert db.scalar(select(func.count()).select_from(AnswerFeedback).where(AnswerFeedback.application_id == uuid.UUID(app_id))) == 0
    assert iv["score"]["cv_total"] is not None and cv_total is not None


def test_interview_access_rules(client):
    anon = TestClient(app)
    job, token, app_id = setup_application(client)
    assert anon.get(f"/api/public/track/{token}/interview").status_code == 404  # none yet
    client.post(f"/api/applications/{app_id}/interview/invite", json={"language": "en"})
    view = anon.get(f"/api/public/track/{token}/interview").json()
    assert view["question"] is None  # nothing is shown before the candidate starts
    assert anon.post(f"/api/public/track/{token}/interview/answer", json={"question_id": str(uuid.uuid4()), "text": "x"}).status_code == 409
    other = TestClient(app)
    register(other, f"other-{u()}@evil.example.org")
    assert other.get(f"/api/applications/{app_id}/interview").status_code == 404  # another organization
    assert anon.get("/api/public/track/bogus.token/interview").status_code == 404


def test_a_weak_interview_never_lowers_the_score(client):
    anon = TestClient(app)
    job, token, app_id = setup_application(client)
    before = client.get(f"/api/applications/{app_id}").json()["score"]
    run_interview(client, anon, token, app_id, ["Not really, I only know the name."] * 12)
    iv = client.get(f"/api/applications/{app_id}/interview").json()["interview"]
    s = iv["score"]
    assert s["interview_total"] is not None and s["interview_total"] < s["cv_total"]  # the interview itself is poor
    assert s["total"] >= s["cv_total"] >= before - 0.01  # and still costs the candidate nothing



def _started(client, anon, token, app_id):
    client.post(f"/api/applications/{app_id}/interview/invite", json={"language": "en"})
    return anon.post(f"/api/public/track/{token}/interview/start", json={"consent_interview": True}).json()


def test_one_question_at_a_time_and_no_going_back(client):
    anon = TestClient(app)
    job, token, app_id = setup_application(client)
    v = _started(client, anon, token, app_id)
    first = v["question"]
    assert first["ordinal"] == 1 and "questions" not in v  # the next questions stay hidden
    v2 = anon.post(f"/api/public/track/{token}/interview/next", json={"question_id": first["id"], "text": STRONG}).json()
    assert v2["question"]["ordinal"] == 2
    # the first question is closed now: neither its answer nor a "next" on it is accepted
    assert anon.post(f"/api/public/track/{token}/interview/answer", json={"question_id": first["id"], "text": "edit"}).status_code == 409
    assert anon.post(f"/api/public/track/{token}/interview/next", json={"question_id": first["id"], "text": ""}).status_code == 409


def test_leaving_the_page_ends_the_interview(client):
    anon = TestClient(app)
    job, token, app_id = setup_application(client)
    v = _started(client, anon, token, app_id)
    anon.post(f"/api/public/track/{token}/interview/next", json={"question_id": v["question"]["id"], "text": STRONG})
    assert anon.post(f"/api/public/track/{token}/interview/leave").json()["status"] in ("completed", "evaluated")
    v = anon.get(f"/api/public/track/{token}/interview").json()
    assert v["ended_reason"] == "left" and v["question"] is None and v["answered"] == 1
    iv = client.get(f"/api/applications/{app_id}/interview").json()["interview"]
    assert iv["ended_reason"] == "left" and sum(1 for q in iv["questions"] if q["answer"] and q["answer"]["text"]) == 1


def test_a_silent_page_ends_the_interview(client):
    from datetime import timedelta

    from app.models import now
    anon = TestClient(app)
    job, token, app_id = setup_application(client)
    _started(client, anon, token, app_id)
    with session_factory()() as db:
        iv = db.scalar(select(Interview).where(Interview.application_id == uuid.UUID(app_id)))
        iv.last_seen_at = now() - timedelta(minutes=5)  # no heartbeat for 5 minutes: the tab was closed
        db.commit()
    v = anon.get(f"/api/public/track/{token}/interview").json()
    assert v["status"] in ("completed", "evaluated") and v["ended_reason"] == "left"


def test_voice_answer_is_transcribed_kept_for_the_recruiter_and_erased(client, monkeypatch):
    from app import storage
    from app.ai import speech
    monkeypatch.setattr(speech, "transcribe", lambda data, mime, lang="": "I designed the warehouse schema in PostgreSQL myself.")
    monkeypatch.setattr(speech, "available", lambda: True)
    anon = TestClient(app)
    job, token, app_id = setup_application(client)
    v = _started(client, anon, token, app_id)
    q = v["question"]
    r = anon.post(f"/api/public/track/{token}/interview/voice", data={"question_id": q["id"], "seconds": "12.5"},
                  files={"file": ("a.webm", b"fake-opus-bytes", "audio/webm")})
    assert r.status_code == 200 and "PostgreSQL" in r.json()["text"]
    assert anon.get(f"/api/public/track/{token}/interview").json()["question"]["has_audio"]
    anon.post(f"/api/public/track/{token}/interview/leave")
    iv = client.get(f"/api/applications/{app_id}/interview").json()["interview"]
    ans = next(x["answer"] for x in iv["questions"] if x["answer"])
    assert ans["input_mode"] == "voice" and ans["audio"] and ans["seconds"] == 12.5
    audio = client.get(f"/api/applications/{app_id}/interview/answers/{ans['id']}/audio")
    assert audio.status_code == 200 and audio.content == b"fake-opus-bytes"
    with session_factory()() as db:
        key = db.scalar(select(InterviewAnswer.audio_key).where(InterviewAnswer.id == uuid.UUID(ans["id"])))
    assert anon.post(f"/api/public/track/{token}/erase").status_code == 200
    try:
        storage.get(key)
        still_there = True
    except Exception:
        still_there = False
    assert not still_there  # the recording goes with the application
