"""Optional e-mail: unsubscribe first, then digest, interview reminder and instant job alerts."""
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import emailer, notifications
from app.db import session_factory
from app.main import app
from app.models import EmailSuppression, Interview, JobAlert, User, now
from app.security import make_unsub_token, read_unsub_token

from .conftest import CV_LINA, CV_YOUSSEF, JOB, apply, published_job, register, verify_email


def u():
    return uuid.uuid4().hex[:8]


def mails_to(addr):
    return [m for m in emailer.outbox if m["to"] == addr.lower()]


def digests(addr):
    return [m for m in mails_to(addr) if "candidature(s)" in m["subject"] or "application(s)" in m["subject"]]


def test_unsubscribe_token_is_signed_and_case_insensitive():
    t = make_unsub_token("Lina.Benali@Example.com")
    assert read_unsub_token(t) == "lina.benali@example.com"
    raw, sig = t.split(".")
    assert read_unsub_token(f"{raw}.{'0' * len(sig)}") is None  # bad signature
    other = make_unsub_token("someone.else@example.com").split(".")[0]
    assert read_unsub_token(f"{other}.{sig}") is None  # a signature cannot be moved to another address
    assert read_unsub_token("garbage") is None and read_unsub_token("a.b") is None


def test_unsubscribe_endpoints_stop_optional_mail_and_alerts_and_can_be_undone():
    anon = TestClient(app)
    cand = TestClient(app)
    email = f"opt-{u()}@mail.example.org"
    register(cand, email, role="candidate")
    verify_email(cand, email)
    cand.post("/api/candidate/profile/cv", files={"file": ("cv.txt", CV_LINA.encode(), "text/plain")})
    prof = cand.get("/api/candidate/profile").json()["data"]
    body = {"title": prof["title"], "summary": prof["summary"], "location": "Casablanca",
            "skills": [s["label"] for s in prof["skills"]], "visible_to_recruiters": False}
    assert cand.put("/api/candidate/profile", json={**body, "alerts": True, "alerts_instant": True}).status_code == 200
    me = cand.get("/api/candidate/profile").json()
    assert me["alerts"] and me["alerts_instant"]

    tok = make_unsub_token(email)
    info = anon.get(f"/api/public/unsubscribe/{tok}").json()
    assert info["unsubscribed"] is False and email not in info["email"] and info["email"].endswith("@mail.example.org")
    assert anon.post(f"/api/public/unsubscribe/{tok}").json()["unsubscribed"] is True
    assert anon.post(f"/api/public/unsubscribe/{tok}").status_code == 200  # idempotent
    with session_factory()() as db:
        assert db.scalar(select(EmailSuppression.id).where(EmailSuppression.email == email))
        alert = db.scalar(select(JobAlert).join(User, User.id == JobAlert.user_id).where(User.email == email))
        assert alert.enabled is False and alert.instant is False
    after = cand.get("/api/candidate/profile").json()
    assert after["alerts"] is False and after["alerts_instant"] is False

    assert anon.post(f"/api/public/unsubscribe/{tok}/resubscribe").json()["unsubscribed"] is False
    assert anon.get(f"/api/public/unsubscribe/{tok}").json()["unsubscribed"] is False
    assert anon.get("/api/public/unsubscribe/nope.nope").status_code == 404
    assert anon.post("/api/public/unsubscribe/nope.nope").status_code == 404


def test_send_optional_skips_suppressed_never_repeats_and_adds_the_unsubscribe_link():
    addr = f"x-{u()}@example.org"
    with session_factory()() as db:
        assert notifications.send_optional(db, addr, "Hi", "Body", "test_kind", "k1", "en")
        assert not notifications.send_optional(db, addr, "Hi", "Body", "test_kind", "k1", "en")  # same key: no repeat
        assert notifications.send_optional(db, addr, "Hi", "Body", "test_kind", "k2", "fr")
        db.add(EmailSuppression(email=addr))
        db.flush()
        assert not notifications.send_optional(db, addr, "Hi", "Body", "test_kind", "k3", "en")
        db.commit()
    sent = mails_to(addr)
    assert len(sent) == 2
    assert f"/unsubscribe/{make_unsub_token(addr)}" in sent[0]["body"] and "Stop all optional" in sent[0]["body"]
    assert "Ne plus recevoir" in sent[1]["body"]
    assert sent[0]["headers"]["List-Unsubscribe"].startswith("<http") and "One-Click" in sent[0]["headers"]["List-Unsubscribe-Post"]
    emailer.send(addr, "Transactional", "still goes through")  # decisions and verification are never suppressed
    assert len(mails_to(addr)) == 3


def test_recruiter_digest_only_when_something_is_new_once_a_day_and_not_if_unsubscribed(client):
    recruiter = f"digest-{u()}@acme.example.org"
    register(client, recruiter)
    with session_factory()() as db:
        assert notifications.send_recruiter_digests(db) >= 0
        db.commit()
    assert digests(recruiter) == []  # nothing new yet
    job = published_job(client)
    apply(client, job["slug"], CV_LINA, f"lina-{u()}@example.com", "Lina Benali")
    apply(client, job["slug"], CV_YOUSSEF, f"youssef-{u()}@example.com", "Youssef El Amrani")
    with session_factory()() as db:
        notifications.send_recruiter_digests(db)
        db.commit()
        notifications.send_recruiter_digests(db)  # a second run the same day sends nothing more
        db.commit()
    got = digests(recruiter)
    assert len(got) == 1 and got[0]["subject"].split()[2] == "2" and job["title"] in got[0]["body"]
    assert "/unsubscribe/" in got[0]["body"] and "/recruiter" in got[0]["body"]

    other = f"digest2-{u()}@acme.example.org"
    c2 = TestClient(app)
    register(c2, other)
    j2 = published_job(c2)
    apply(c2, j2["slug"], CV_LINA, f"l2-{u()}@example.com", "Lina Benali")
    with session_factory()() as db:
        db.add(EmailSuppression(email=other))
        db.commit()
        notifications.send_recruiter_digests(db)
        db.commit()
    assert digests(other) == []


def test_interview_reminder_is_sent_once_close_to_the_deadline_and_respects_opt_out(client):
    anon = TestClient(app)
    register(client, f"rem-{u()}@acme.example.org")
    job = published_job(client)
    cand_mail, cand2_mail = f"rem-c-{u()}@example.com", f"rem-d-{u()}@example.com"
    tok = apply(client, job["slug"], CV_LINA, cand_mail, "Lina Benali")
    tok2 = apply(client, job["slug"], CV_YOUSSEF, cand2_mail, "Youssef El Amrani")
    sl = client.get(f"/api/jobs/{job['id']}/shortlist").json()
    ids = [m["id"] for m in sl["members"] + sl["below"]]
    for app_id in ids[:2]:
        assert client.post(f"/api/applications/{app_id}/interview/invite", json={"language": "en"}).status_code == 200
    with session_factory()() as db:
        ivs = db.scalars(select(Interview).where(Interview.application_id.in_([uuid.UUID(i) for i in ids[:2]]))).all()
        assert len(ivs) == 2
        for iv in ivs:
            iv.expires_at = now() + timedelta(hours=20)
        db.commit()
        iv_ids = [iv.id for iv in ivs]
        db.add(EmailSuppression(email=cand2_mail))
        db.commit()
        notifications.send_interview_reminders(db)
        db.commit()
        notifications.send_interview_reminders(db)
        db.commit()
    first = [m for m in mails_to(cand_mail) if "Reminder" in m["subject"]]
    assert len(first) == 1 and "/interview" in first[0]["body"] and "/unsubscribe/" in first[0]["body"]
    assert [m for m in mails_to(cand2_mail) if "Reminder" in m["subject"]] == []  # opted out
    link = next(x for x in first[0]["body"].split() if "/track/" in x)
    token = link.split("/track/")[1].split("/")[0]
    assert anon.get(f"/api/public/track/{token}/interview").status_code == 200  # the link in the mail really opens it
    with session_factory()() as db:
        assert all(db.get(Interview, i).reminder_sent_at for i in iv_ids)

    # an interview that is far from its deadline is not reminded
    register(client, f"rem2-{u()}@acme.example.org")
    far_job = published_job(client)
    far_mail = f"rem-f-{u()}@example.com"
    apply(client, far_job["slug"], CV_LINA, far_mail, "Lina Benali")
    far_app = (lambda s: (s["members"] + s["below"])[0]["id"])(client.get(f"/api/jobs/{far_job['id']}/shortlist").json())
    client.post(f"/api/applications/{far_app}/interview/invite", json={"language": "fr"})
    with session_factory()() as db:
        notifications.send_interview_reminders(db)
        db.commit()
    assert [m for m in mails_to(far_mail) if "Rappel" in m["subject"]] == []
    assert tok and tok2


def test_instant_alert_goes_only_to_opted_in_matching_candidates_once(client):
    def candidate(instant: bool, weekly: bool = True):
        c, email = TestClient(app), f"alert-{u()}@mail.example.org"
        register(c, email, role="candidate")
        verify_email(c, email)
        c.post("/api/candidate/profile/cv", files={"file": ("cv.txt", CV_LINA.encode(), "text/plain")})
        p = c.get("/api/candidate/profile").json()["data"]
        r = c.put("/api/candidate/profile", json={"title": p["title"], "summary": p["summary"], "location": "Casablanca",
                                                  "skills": [s["label"] for s in p["skills"]], "visible_to_recruiters": False,
                                                  "alerts": weekly, "alerts_instant": instant})
        assert r.status_code == 200, r.text
        return email

    yes, weekly_only, silent = candidate(True), candidate(False), candidate(True, weekly=False)
    register(client, f"pub-{u()}@acme.example.org")
    job = published_job(client)  # eager tasks: the alert task has already run
    new_job = lambda addr: [m for m in mails_to(addr) if "New job for you" in m["subject"] or "Nouvelle offre" in m["subject"]]  # noqa: E731
    got = new_job(yes)
    assert len(got) == 1 and f"/jobs/{job['slug']}" in got[0]["body"] and "/unsubscribe/" in got[0]["body"]
    assert new_job(weekly_only) == [] and new_job(silent) == []
    client.post(f"/api/jobs/{job['id']}/publish")  # publishing again must not alert again
    assert len(new_job(yes)) == 1
    # a candidate who unsubscribed after opting in is skipped on the next job
    TestClient(app).post(f"/api/public/unsubscribe/{make_unsub_token(yes)}")
    published_job(client, {**JOB, "title": "Data Scientist Senior"})
    assert len(new_job(yes)) == 1
