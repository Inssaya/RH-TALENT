"""AI interview, end to end on a real database: invite -> candidate answers -> evaluation -> recruiter rating."""
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import emailer
from app.db import session_factory
from app.main import app
from app.models import AnswerFeedback, Application, Interview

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
    for q, text in zip(view["questions"], answers, strict=False):
        assert anon.post(f"/api/public/track/{token}/interview/answer", json={"question_id": q["id"], "text": text}).status_code == 200
    r = anon.post(f"/api/public/track/{token}/interview/complete")
    assert r.status_code == 200, r.text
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
    q = anon.get(f"/api/public/track/{token}/interview").json()["questions"][0]["id"]
    assert anon.post(f"/api/public/track/{token}/interview/answer", json={"question_id": q, "text": "x"}).status_code == 409  # not started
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
