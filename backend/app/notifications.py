"""Optional e-mail: recruiter digest, interview reminder, instant job alerts, weekly alerts.

Every optional message goes through `send_optional`: it skips suppressed addresses (unsubscribed), never sends the same
(kind, key) twice, and ends with a one-click unsubscribe link (also sent as a List-Unsubscribe header). Transactional
mail (verification, decisions, invitations a person asked for) keeps using `emailer.send` and is not suppressible.
"""
import logging
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import emailer
from .config import get_settings
from .models import (
    Application,
    CandidateProfile,
    EmailLog,
    EmailSuppression,
    Interview,
    Job,
    JobAlert,
    Membership,
    User,
    now,
)
from .security import make_unsub_token

log = logging.getLogger("tm.notify")
INSTANT_MIN_SCORE = 60.0
INSTANT_MAX_PER_JOB = 100
REMIND_WITHIN_HOURS = 48

_FOOTER = {
    "en": "\n\n--\nYou receive this optional e-mail from TalentMatch. Stop all optional e-mails: {url}",
    "fr": "\n\n--\nVous recevez cet e-mail facultatif de TalentMatch. Ne plus recevoir d'e-mails facultatifs : {url}",
}


def unsubscribe_url(email: str) -> str:
    return f"{get_settings().public_url}/unsubscribe/{make_unsub_token(email)}"


def is_suppressed(db: Session, email: str) -> bool:
    return db.scalar(select(EmailSuppression.id).where(EmailSuppression.email == email.strip().lower())) is not None


def send_optional(db: Session, to: str, subject: str, body: str, kind: str, key: str, locale: str = "en") -> bool:
    """True if the mail was sent. False if the address opted out or this (kind, key) was already sent."""
    to = to.strip().lower()
    if is_suppressed(db, to):
        return False
    if db.scalar(select(EmailLog.id).where(EmailLog.kind == kind, EmailLog.key == key)):
        return False
    try:  # the unique constraint is the real guard if two workers race
        with db.begin_nested():
            db.add(EmailLog(kind=kind, key=key, recipient=to))
            db.flush()
    except IntegrityError:
        return False
    url = unsubscribe_url(to)
    emailer.send(to, subject, body + _FOOTER.get(locale, _FOOTER["en"]).format(url=url),
                 headers={"List-Unsubscribe": f"<{url}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})
    return True


# ------------------------------------------------------------------ recruiter digest
_DIGEST = {
    "en": ("TalentMatch: {n} new application(s) in the last 24 hours",
           "Hello {name},\n\nNew applications in the last 24 hours:\n{lines}\n{interviews}\nOpen your dashboard: {link}\n"),
    "fr": ("TalentMatch : {n} nouvelle(s) candidature(s) ces dernières 24 heures",
           "Bonjour {name},\n\nNouvelles candidatures ces dernières 24 heures :\n{lines}\n{interviews}\nOuvrez votre tableau de bord : {link}\n"),
}


def send_recruiter_digests(db: Session) -> int:
    """One e-mail per recruiter per day, only if there is something new: applications and finished interviews."""
    since = now() - timedelta(hours=24)
    today = now().date().isoformat()
    sent = 0
    for user in db.scalars(select(User).where(User.role == "recruiter", User.email_verified_at.is_not(None))):
        orgs = [m.organization_id for m in db.scalars(select(Membership).where(Membership.user_id == user.id))]
        if not orgs:
            continue
        rows = db.execute(select(Job.title, func.count(Application.id)).join(Application, Application.job_id == Job.id)
                          .where(Job.organization_id.in_(orgs), Application.submitted_at >= since)
                          .group_by(Job.title).order_by(func.count(Application.id).desc())).all()
        done = db.scalar(select(func.count(Interview.id)).join(Application, Application.id == Interview.application_id)
                         .join(Job, Job.id == Application.job_id)
                         .where(Job.organization_id.in_(orgs), Interview.status == "evaluated",
                                Interview.completed_at >= since)) or 0
        if not rows and not done:
            continue
        loc = user.locale if user.locale in _DIGEST else "en"
        subject, body = _DIGEST[loc]
        n = sum(c for _, c in rows)
        lines = "\n".join(f"- {t}: {c}" for t, c in rows) or "-"
        interviews = ((f"AI interviews finished and ready to review: {done}\n" if loc == "en"
                       else f"Entretiens IA terminés à examiner : {done}\n") if done else "")
        link = f"{get_settings().public_url}/recruiter"
        if send_optional(db, user.email, subject.format(n=n), body.format(name=user.full_name, lines=lines, interviews=interviews,
                                                                         link=link), "recruiter_digest", f"{user.id}:{today}", loc):
            sent += 1
    return sent


# ------------------------------------------------------------------ interview reminder
_REMIND = {
    "en": ("Reminder: your short interview for {job} closes soon",
           "Hello {name},\n\nYou were invited to answer a few written questions for \"{job}\" at {org}. The link stops working on "
           "{date}. It is optional, and your application stays as it is if you skip it.\n{link}\n"),
    "fr": ("Rappel : votre court entretien pour {job} se termine bientôt",
           "Bonjour {name},\n\nVous avez été invité(e) à répondre à quelques questions écrites pour « {job} » chez {org}. Le lien "
           "cessera de fonctionner le {date}. C'est facultatif, et votre candidature reste telle quelle si vous passez.\n{link}\n"),
}


def send_interview_reminders(db: Session) -> int:
    from .services import issue_magic_link, tracking_link
    t = now()
    sent = 0
    due = db.scalars(select(Interview).where(Interview.status.in_(("invited", "started")), Interview.reminder_sent_at.is_(None),
                                             Interview.expires_at > t,
                                             Interview.expires_at <= t + timedelta(hours=REMIND_WITHIN_HOURS)))
    for iv in due:
        app = db.get(Application, iv.application_id)
        applicant = app.applicant
        loc = iv.language if iv.language in _REMIND else "en"
        subject, body = _REMIND[loc]
        link = tracking_link(app, issue_magic_link(app)) + "/interview"
        ok = send_optional(db, applicant.email, subject.format(job=app.job.title), body.format(
            name=applicant.full_name, job=app.job.title, org=app.job.organization.name,
            date=iv.expires_at.date().isoformat(), link=link), "interview_reminder", str(iv.id), loc)
        iv.reminder_sent_at = t  # also when suppressed: do not look at this interview again
        sent += int(ok)
    return sent


# ------------------------------------------------------------------ instant job alerts
_INSTANT = {
    "en": ("New job for you: {job}", "Hello {name},\n\nA new job that matches your profile was just published:\n{job} at {org} ({city})\n{link}\n"),
    "fr": ("Nouvelle offre pour vous : {job}", "Bonjour {name},\n\nUne nouvelle offre qui correspond à votre profil vient d'être publiée :\n{job} chez {org} ({city})\n{link}\n"),
}


def send_instant_job_alerts(db: Session, job_id) -> int:
    """Called once when a job is published. Only candidates who ticked the instant option, whose profile matches."""
    from .ai.scoring import DEFAULT_WEIGHTS, compute_score
    from .ai.extraction import profile_text
    from .services import current_version
    job = db.get(Job, job_id)
    if job is None or job.status != "published":
        return 0
    v = current_version(db, job)
    if v is None or v.embedding is None:
        return 0
    q = (select(JobAlert, User, CandidateProfile).join(User, User.id == JobAlert.user_id)
         .join(CandidateProfile, CandidateProfile.user_id == User.id)
         .where(JobAlert.enabled.is_(True), JobAlert.instant.is_(True), User.email_verified_at.is_not(None),
                CandidateProfile.embedding.is_not(None))
         .order_by(CandidateProfile.embedding.cosine_distance(v.embedding)).limit(300))
    sent = 0
    for alert, user, prof in db.execute(q):
        if sent >= INSTANT_MAX_PER_JOB:
            break
        r = compute_score(v.draft, job.weights or DEFAULT_WEIGHTS, prof.data, profile_text(prof.data), job_emb=v.embedding,
                          profile_emb=prof.embedding, fast=True)
        if r["knockout_failed"] or r["total"] < INSTANT_MIN_SCORE:
            continue
        loc = user.locale if user.locale in _INSTANT else "en"
        subject, body = _INSTANT[loc]
        link = f"{get_settings().public_url}/jobs/{job.slug}"
        if send_optional(db, user.email, subject.format(job=job.title), body.format(
                name=user.full_name, job=job.title, org=job.organization.name, city=job.city or "remote", link=link),
                "instant_alert", f"{job.id}:{user.id}", loc):
            sent += 1
    return sent
