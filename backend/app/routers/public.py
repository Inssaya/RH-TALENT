"""Public API: job board, account-less application, tracking by magic link."""
import logging
import re
from datetime import timedelta

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, EmailStr
from sqlalchemy import Text, func, or_, select
from sqlalchemy.orm import Session

from .. import audit, emailer
from ..ai import parsing
from ..ai.embeddings import embed
from ..ai.extraction import extract_profile, profile_text
from ..config import get_settings
from ..db import get_db
from ..deps import current_user_optional
from ..models import (
    Applicant,
    Application,
    EmailSuppression,
    ExternalJob,
    Job,
    JobAlert,
    JobVersion,
    Organization,
    User,
    now,
)
from ..ratelimit import client_ip, hit, limiter
from ..services import (
    FINAL,
    antivirus,
    application_by_token,
    candidate_status,
    erase_application,
    export_person,
    issue_magic_link,
    open_dsr,
    record_consent,
    refresh_shortlist,
    store_document,
    tracking_link,
)
from ..tasks import enqueue, process

log = logging.getLogger("tm.public")
router = APIRouter(prefix="/public", tags=["public"])


def public_job(job: Job, org: Organization, draft: dict | None = None) -> dict:
    out = {"slug": job.slug, "title": job.title, "city": job.city, "country": job.country, "remote": job.remote,
           "contract_type": job.contract_type, "published_at": job.published_at.isoformat() if job.published_at else None,
           "organization": {"name": org.name, "slug": org.slug, "verified": org.verified, "sector": org.sector,
                            "city": org.city, "website": org.website, "description": org.description}}
    if draft is not None:
        out["draft"] = {k: draft.get(k) for k in (
            "description", "missions", "min_years_experience", "education_level", "languages", "skills_required",
            "skills_nice", "requirements", "salary_min", "salary_max", "currency", "lang")}
    return out


EXTERNAL_MAX_AGE_DAYS = 60
_AI_DATA_RX = re.compile(r"\b(data|ai|ia|ml|nlp|machine learning|deep learning|big data|intelligence artificielle|"
                         r"data science|analytics|power bi|bi)\b", re.I)
_PFE_RX = re.compile(r"\bpfe\b|fin d.etudes", re.I)


def _priority(contract_type: str, text: str) -> int:
    """Ranking tier: 2 = PFE and AI/data, 1 = PFE or AI/data, 0 = everything else."""
    pfe = contract_type == "internship_pfe" or bool(_PFE_RX.search(text or ""))
    return int(pfe) + int(bool(_AI_DATA_RX.search(text or "")))


def public_external_job(ext: ExternalJob) -> dict:
    """Same JSON shape public_job() returns, so JobCard needs only one extra branch --
    plus external_url/source_name, which is how that branch tells an externally-sourced
    posting apart from one of this platform's own jobs (see JobCard.tsx)."""
    at = ext.posted_at or ext.fetched_at
    return {"title": ext.title, "city": ext.city, "country": ext.country, "remote": ext.remote,
            "contract_type": ext.contract_type, "published_at": at.isoformat() if at else None,
            "organization": {"name": ext.company_name, "slug": "", "verified": False, "sector": "",
                             "city": ext.city, "website": "", "description": ""},
            "external_url": ext.source_url, "source_name": ext.source_name}


@router.get("/jobs")
def search(q: str = "", city: str = "", remote: str = "", contract: str = "", sector: str = "", page: int = 1,
           mode: str = "", db: Session = Depends(get_db)):
    page = max(1, min(page, 500))
    stmt = (select(Job, Organization).join(Organization, Organization.id == Job.organization_id)
            .join(JobVersion, (JobVersion.job_id == Job.id) & (JobVersion.number == Job.current_version))
            .where(Job.status == "published", Organization.status == "active"))
    if city.strip():
        stmt = stmt.where(Job.city.ilike(f"%{city.strip()[:60]}%"))
    if remote in ("onsite", "hybrid", "remote"):
        stmt = stmt.where(Job.remote == remote)
    if contract:
        stmt = stmt.where(Job.contract_type == contract)
    if sector.strip():
        # Structured category filter (homepage category chips): Organization.sector is free text
        # (recruiters can type anything on the org settings page -- see recruiter/org/page.tsx), and the
        # seed data uses short single-word lowercase values ("tech", "finance", ...), so an ILIKE
        # substring match is both exact for the seed data and tolerant of "Technology"-style variants,
        # without the AI-search relevance threshold's false negatives/positives on short category words.
        stmt = stmt.where(Organization.sector.ilike(f"%{sector.strip()[:60]}%"))

    # "AI search": semantic match on free-text query, reusing the exact pgvector pattern proven in
    # matching.recommend_jobs (JobVersion.embedding.cosine_distance). Works with any configured
    # embeddings provider, including the default dependency-free "hash" one. Falls back to the plain
    # ILIKE path below when mode isn't "ai" or there's no query text to embed.
    #
    # Unlike the keyword path, this doesn't paginate the full set: like matching.recommend_jobs, it
    # returns only the top AI_MATCH_LIMIT nearest jobs by cosine distance (best matches, not "everything
    # reordered"), so `total` reflects what's actually returned rather than every published job.
    if mode == "ai" and q.strip():
        AI_MATCH_LIMIT = 20
        # Relevance cutoff: cosine floor below which a job is "not a real match" (AI_SEARCH_MIN_COS, else SEM_LOW);
        # pgvector's cosine_distance is 1 - cosine_similarity, so the distance ceiling is 1 - floor. Without it a
        # nonsense query would still return AI_MATCH_LIMIT "matches" ranked by distance alone.
        try:
            query_emb = embed(q.strip()[:4000])
        except RuntimeError:
            # The embedding service is down. Never mix in another provider's vectors; degrade to keyword search.
            log.warning("AI search unavailable (embedding service), falling back to keyword search", exc_info=True)
            query_emb = None
        if query_emb is not None:
            st = get_settings()
            ai_max_distance = 1 - (st.ai_search_min_cos if st.ai_search_min_cos is not None else st.sem_low)
            distance = JobVersion.embedding.cosine_distance(query_emb)
            rows = db.execute(stmt.where(distance <= ai_max_distance).order_by(distance)
                              .limit(AI_MATCH_LIMIT)).all()
            return {"total": len(rows), "page": 1, "items": [public_job(j, o) for j, o in rows]}

    if q.strip():
        like = f"%{q.strip()[:80]}%"
        stmt = stmt.where(or_(Job.title.ilike(like), Organization.name.ilike(like),
                              JobVersion.draft["description"].astext.ilike(like),
                              func.cast(JobVersion.draft["skills_required"], Text).ilike(like)))
    # Order: priority tier first (PFE and/or AI/data topics), then newest first. A few hundred rows, so ranking in
    # Python is fine here.
    internal = db.execute(stmt.order_by(Job.published_at.desc()).limit(500)).all()
    # Platform jobs only. Jobs found elsewhere on the web live in their own section (/public/external-jobs):
    # they are never mixed into this list, the recruiter dashboards or the scoring.
    entries = [(_priority(j.contract_type, j.title), 1, it["published_at"] or "", it)
               for j, o in internal for it in [public_job(j, o)]]

    entries.sort(key=lambda t: (t[0], t[1], t[2]), reverse=True)
    items = [t[3] for t in entries[(page - 1) * 20: page * 20]]
    return {"total": len(entries), "page": page, "items": items}


@router.get("/organizations")
def organizations(q: str = "", db: Session = Depends(get_db)):
    """Directory of active organizations that currently have at least one published job."""
    counts = (select(Job.organization_id, func.count().label("n")).where(Job.status == "published")
              .group_by(Job.organization_id).subquery())
    stmt = (select(Organization, counts.c.n).join(counts, counts.c.organization_id == Organization.id)
            .where(Organization.status == "active"))
    if q.strip():
        like = f"%{q.strip()[:80]}%"
        stmt = stmt.where(or_(Organization.name.ilike(like), Organization.sector.ilike(like), Organization.city.ilike(like)))
    rows = db.execute(stmt.order_by(counts.c.n.desc(), Organization.name).limit(200)).all()
    return [{"name": o.name, "slug": o.slug, "sector": o.sector, "city": o.city, "country": o.country,
             "verified": o.verified, "open_jobs": n} for o, n in rows]


@router.get("/organizations/{slug}")
def organization(slug: str, db: Session = Depends(get_db)):
    org = db.scalar(select(Organization).where(Organization.slug == slug, Organization.status == "active"))
    if not org:
        raise HTTPException(404, "Not found")
    rows = db.execute(select(Job, Organization).join(Organization, Organization.id == Job.organization_id)
                      .where(Job.organization_id == org.id, Job.status == "published")
                      .order_by(Job.published_at.desc()).limit(100)).all()
    return {"name": org.name, "slug": org.slug, "sector": org.sector, "size": org.size, "city": org.city,
            "country": org.country, "website": org.website, "description": org.description, "verified": org.verified,
            "jobs": [public_job(j, o) for j, o in rows]}


@router.get("/jobs/{slug}")
def job_detail(slug: str, db: Session = Depends(get_db)):
    row = db.execute(select(Job, Organization, JobVersion).join(Organization, Organization.id == Job.organization_id)
                     .join(JobVersion, (JobVersion.job_id == Job.id) & (JobVersion.number == Job.current_version))
                     .where(Job.slug == slug)).first()
    if not row or row[0].status not in ("published", "closed") or row[1].status != "active":
        raise HTTPException(404, "Not found")
    job, org, v = row
    return {**public_job(job, org, v.draft), "open": job.status == "published"}


@router.get("/sitemap")
def sitemap(db: Session = Depends(get_db)):
    rows = db.execute(select(Job.slug, Job.published_at).where(Job.status == "published").limit(5000)).all()
    return [{"slug": s, "at": p.isoformat() if p else None} for s, p in rows]


def _turnstile(token: str | None, ip: str) -> None:
    secret = get_settings().turnstile_secret
    if not secret:
        return
    try:
        r = httpx.post("https://challenges.cloudflare.com/turnstile/v0/siteverify", timeout=8,
                       data={"secret": secret, "response": token or "", "remoteip": ip})
        ok = r.json().get("success", False)
    except Exception:
        ok = False
    if not ok:
        raise HTTPException(400, "Captcha verification failed")


def create_application(db: Session, job: Job, *, email: str, full_name: str, phone: str, locale: str,
                       data: bytes, filename: str, source: str, user: User | None, ip: str) -> tuple[Application, str]:
    email = email.strip().lower()
    # An account only ever owns applicant records created while logged in; anonymous applications are
    # matched by e-mail among anonymous records. Nothing is linked on the strength of an unverified e-mail.
    if user:
        applicant = db.scalar(select(Applicant).where(Applicant.user_id == user.id))
    else:
        applicant = db.scalar(select(Applicant).where(Applicant.email == email, Applicant.user_id.is_(None)))
    if not applicant:
        applicant = Applicant(email=email, full_name=full_name.strip(), phone=phone.strip(), locale=locale,
                              user_id=user.id if user else None)
        db.add(applicant)
        db.flush()
    else:
        applicant.full_name = full_name.strip() or applicant.full_name
        applicant.phone = phone.strip() or applicant.phone
    if db.scalar(select(Application.id).where(Application.job_id == job.id, Application.applicant_id == applicant.id)):
        raise HTTPException(409, "You have already applied to this job")
    doc = store_document(db, data, filename, owner_user_id=None)
    app = Application(job_id=job.id, applicant_id=applicant.id, document_id=doc.id, source=source)
    token = issue_magic_link(app)
    db.add(app)
    db.flush()
    record_consent(db, "application", True, applicant_id=applicant.id, user_id=user.id if user else None)
    audit.log(db, "application.submitted", actor_label="candidate", resource=f"application:{app.id}",
              organization_id=job.organization_id, ip=ip, payload={"source": source})
    emailer.send_template("received", locale, email, name=applicant.full_name, job=job.title,
                          org=job.organization.name, link=tracking_link(app, token),
                          days=get_settings().magic_link_days)
    return app, token


@router.post("/jobs/{slug}/extract-cv")
async def extract_cv(slug: str, request: Request, turnstile: str | None = Form(None),
                     file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Guest-apply step 1: parse a CV in memory only (no DB row, no stored file) and return the
    name/e-mail/phone a guest can review and edit before actually applying. Turnstile-gated and
    rate-limited since this runs the full parse+LLM-extraction pipeline, the expensive part of
    the flow. Nothing here is persisted; the guest re-sends the same file to /apply to confirm."""
    ip = client_ip(request)
    if not hit(f"extract:{ip}", 5, 3600):
        raise HTTPException(429, "Too many attempts, please retry later")
    _turnstile(turnstile, ip)
    job = db.scalar(select(Job).where(Job.slug == slug, Job.status == "published"))
    if not job:
        raise HTTPException(404, "This job is not open")
    data = await file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    if len(data) > get_settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File larger than {get_settings().max_upload_mb} MB")
    if not data:
        raise HTTPException(422, "Empty file")
    try:
        parsing.sniff(data, file.filename or "cv")
    except parsing.UnsupportedFile as exc:
        raise HTTPException(415, f"Unsupported file: {exc}") from exc
    if antivirus(data) == "infected":
        raise HTTPException(422, "The file was rejected by the antivirus")
    parsed = parsing.parse_document(data, file.filename or "cv")
    if parsed.quality == 0 and not parsed.text:
        raise HTTPException(422, "We could not read this document. Try a PDF or DOCX file.")
    profile, _degraded = extract_profile(parsed.text, job.organization_id)
    return {"full_name": profile.get("full_name", ""), "email": profile.get("email", ""),
           "phone": profile.get("phone", "")}


async def _cv_embedding(request: Request, file: UploadFile):
    """Parse an uploaded CV in memory only (parse -> extract profile -> embed) and return its embedding. Nothing is
    persisted: no Document row, no CandidateProfile. Shared by both search-by-CV endpoints."""
    ip = client_ip(request)
    if not hit(f"search-cv:{ip}", 10, 3600):
        raise HTTPException(429, "Too many attempts, please retry later")
    data = await file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    if len(data) > get_settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File larger than {get_settings().max_upload_mb} MB")
    if not data:
        raise HTTPException(422, "Empty file")
    try:
        parsing.sniff(data, file.filename or "cv")
    except parsing.UnsupportedFile as exc:
        raise HTTPException(415, f"Unsupported file: {exc}") from exc
    if antivirus(data) == "infected":
        raise HTTPException(422, "The file was rejected by the antivirus")
    parsed = parsing.parse_document(data, file.filename or "cv")
    if parsed.quality == 0 and not parsed.text:
        raise HTTPException(422, "We could not read this document. Try a PDF or DOCX file.")
    profile, _degraded = extract_profile(parsed.text)
    return embed(profile_text(profile))


@router.post("/jobs/search-by-cv")
async def search_by_cv(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Homepage 'Search by CV' mode: rank this platform's published jobs against an uploaded CV (same cosine
    pattern and sem_low relevance cutoff as mode=ai text search in search() above)."""
    cv_emb = await _cv_embedding(request, file)
    AI_MATCH_LIMIT = 20
    distance = JobVersion.embedding.cosine_distance(cv_emb)
    ai_max_distance = 1 - get_settings().sem_low
    stmt = (select(Job, Organization).join(Organization, Organization.id == Job.organization_id)
            .join(JobVersion, (JobVersion.job_id == Job.id) & (JobVersion.number == Job.current_version))
            .where(Job.status == "published", Organization.status == "active", distance <= ai_max_distance)
            .order_by(distance).limit(AI_MATCH_LIMIT))
    rows = db.execute(stmt).all()
    return {"total": len(rows), "items": [public_job(j, o) for j, o in rows]}


# ---------------------------------------------------------------- external jobs (a separate section)
def _external_base():
    recent = now() - timedelta(days=EXTERNAL_MAX_AGE_DAYS)
    return select(ExternalJob).where(
        ExternalJob.status == "active", func.coalesce(ExternalJob.posted_at, ExternalJob.fetched_at) >= recent)


@router.get("/external-jobs")
def search_external(q: str = "", city: str = "", remote: str = "", contract: str = "", page: int = 1,
                    mode: str = "", db: Session = Depends(get_db)):
    """Jobs found on other websites (linked out, never applied to here). Same search modes as /jobs:
    keyword filters, or mode=ai (describe what you want; semantic match with the same relevance floor)."""
    page = max(1, min(page, 500))
    stmt = _external_base()
    if city.strip():
        stmt = stmt.where(ExternalJob.city.ilike(f"%{city.strip()[:60]}%"))
    if remote in ("onsite", "hybrid", "remote"):
        stmt = stmt.where(ExternalJob.remote == remote)
    if contract:
        stmt = stmt.where(ExternalJob.contract_type == contract)
    if mode == "ai" and q.strip():
        try:
            query_emb = embed(q.strip()[:4000])
        except RuntimeError:
            log.warning("AI search unavailable (embedding service), falling back to keyword search", exc_info=True)
            query_emb = None
        if query_emb is not None:
            st = get_settings()
            floor = st.ai_search_min_cos if st.ai_search_min_cos is not None else st.sem_low
            distance = ExternalJob.embedding.cosine_distance(query_emb)
            rows = db.scalars(stmt.where(ExternalJob.embedding.is_not(None), distance <= 1 - floor)
                              .order_by(distance).limit(20)).all()
            return {"total": len(rows), "page": 1, "items": [public_external_job(e) for e in rows]}
    if q.strip():
        like = f"%{q.strip()[:80]}%"
        stmt = stmt.where(or_(ExternalJob.title.ilike(like), ExternalJob.company_name.ilike(like),
                              ExternalJob.description.ilike(like),
                              func.cast(ExternalJob.skills, Text).ilike(like)))
    # Same ranking as before the split: PFE and AI/data postings first, then newest first. A few hundred to a few
    # thousand rows, so ranking in Python is fine.
    rows = db.scalars(stmt.limit(3000)).all()
    rows.sort(key=lambda e: (_priority(e.contract_type, e.title), (e.posted_at or e.fetched_at).isoformat()), reverse=True)
    items = [public_external_job(e) for e in rows[(page - 1) * 20: page * 20]]
    return {"total": len(rows), "page": page, "items": items}


@router.post("/external-jobs/search-by-cv")
async def search_external_by_cv(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Same as /jobs/search-by-cv, ranked against external jobs instead."""
    cv_emb = await _cv_embedding(request, file)
    distance = ExternalJob.embedding.cosine_distance(cv_emb)
    rows = db.scalars(_external_base().where(ExternalJob.embedding.is_not(None),
                                             distance <= 1 - get_settings().sem_low)
                      .order_by(distance).limit(20)).all()
    return {"total": len(rows), "items": [public_external_job(e) for e in rows]}


@router.post("/jobs/{slug}/apply")
async def apply(slug: str, request: Request, full_name: str = Form(..., min_length=2, max_length=200),
                email: str = Form(..., max_length=320), phone: str = Form("", max_length=40),
                locale: str = Form("fr"), consent: bool = Form(...), turnstile: str | None = Form(None),
                file: UploadFile = File(...), user: User | None = Depends(current_user_optional),
                db: Session = Depends(get_db)):
    ip = client_ip(request)
    if not hit(f"apply:{ip}", 5, 3600) or not hit(f"apply-mail:{email.lower()}", 3, 86400):
        raise HTTPException(429, "Too many applications, please retry later")
    if not consent:
        raise HTTPException(422, "Consent to the privacy notice is required to apply")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(422, "Invalid e-mail address")
    _turnstile(turnstile, ip)
    job = db.scalar(select(Job).where(Job.slug == slug, Job.status == "published"))
    if not job:
        raise HTTPException(404, "This job is not open")
    data = await file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    app, token = create_application(db, job, email=email, full_name=full_name, phone=phone,
                                    locale=locale if locale in ("fr", "en", "ar") else "fr", data=data,
                                    filename=file.filename or "cv", source="public", user=user, ip=ip)
    db.commit()
    enqueue(process, str(app.id))
    return {"ok": True, "tracking_token": token}


# ---------------------------------------------------------------- tracking (magic link)
def _by_token(db: Session, token: str) -> Application:
    app = application_by_token(db, token)
    if not app:
        raise HTTPException(404, "This link is invalid or has expired")
    return app


def tracking_view(app: Application) -> dict:
    status = candidate_status(app)
    out = {"job": {"title": app.job.title, "slug": app.job.slug, "organization": app.job.organization.name},
           "status": status, "submitted_at": app.submitted_at.isoformat(), "processing": app.processing,
           "human_review_requested": app.human_review_requested,
           "can_withdraw": app.status not in FINAL}
    if status == "not_retained" and app.score:
        # the candidate sees which requirements were not demonstrated, never a rank against others
        d = app.score.detail
        out["explanation"] = {
            "reason": app.rejection_reason,
            "missing_skills": [r["label"] for r in d.get("skills", []) if r["match"] < 1 and r["kind"] == "required"],
            "requirements": [{"text": r["text"], "status": r["status"]} for r in d.get("requirements", [])],
            "decided_by": "human",
        }
    return out


class ResendIn(BaseModel):
    email: EmailStr


@router.post("/track/resend", dependencies=[Depends(limiter("track-resend", 10, 3600))])
def resend_tracking_links(body: ResendIn, db: Session = Depends(get_db)):
    """Account-less candidates who lost their link. The answer is always the same, whether or not the address
    has applications, so this cannot be used to find out who applied where; the links only ever go to the address
    on file. At most 3 mails per hour per address."""
    email = body.email.strip().lower()
    reply = {"ok": True}
    if not hit(f"track-resend:{email}", 3, 3600):
        return reply
    apps = db.scalars(select(Application).join(Applicant).where(Applicant.email == email, Applicant.user_id.is_(None))
                      .order_by(Application.submitted_at.desc()).limit(20)).all()
    if not apps:
        return reply
    base = get_settings().public_url
    lines = "\n".join(f"- {a.job.title} ({a.job.organization.name}): {base}/track/{issue_magic_link(a)}" for a in apps)
    emailer.send(email, "TalentMatch : vos liens de suivi / your tracking links",
                 f"Bonjour,\n\nVoici les liens pour suivre vos candidatures (valables {get_settings().magic_link_days} jours) :\n{lines}\n\n"
                 f"Hello,\n\nHere are the links to follow your applications (valid {get_settings().magic_link_days} days):\n{lines}\n\n"
                 "Si vous n'avez rien demandé, ignorez ce message. / If you did not ask for this, ignore this message.\n\nTalentMatch")
    return reply


@router.get("/track/{token}")
def track(token: str, db: Session = Depends(get_db)):
    return tracking_view(_by_token(db, token))


class InterviewStartIn(BaseModel):
    consent_interview: bool
    consent_training: bool = False


class InterviewAnswerIn(BaseModel):
    question_id: str
    text: str = ""


def _interview(db: Session, app: Application):
    from .. import interview_service  # noqa: F401
    from ..models import Interview
    iv = db.scalar(select(Interview).where(Interview.application_id == app.id))
    if iv is None:
        raise HTTPException(404, "There is no interview for this application")
    return iv


@router.get("/track/{token}/interview")
def interview_get(token: str, db: Session = Depends(get_db)):
    from .. import interview_service as svc
    app = _by_token(db, token)
    return svc.candidate_view(app, _interview(db, app))


@router.post("/track/{token}/interview/start")
def interview_start(token: str, body: InterviewStartIn, db: Session = Depends(get_db)):
    from .. import interview_service as svc
    app = _by_token(db, token)
    iv = _interview(db, app)
    svc.start(db, app, iv, body.consent_interview, body.consent_training)
    return svc.candidate_view(app, iv)


@router.post("/track/{token}/interview/answer")
def interview_answer(token: str, body: InterviewAnswerIn, db: Session = Depends(get_db)):
    from .. import interview_service as svc
    app = _by_token(db, token)
    iv = _interview(db, app)
    svc.save_answer(db, iv, body.question_id, body.text)
    return {"ok": True}


@router.post("/track/{token}/interview/complete")
def interview_complete(token: str, db: Session = Depends(get_db)):
    from .. import interview_service as svc
    from ..tasks import evaluate_interview
    app = _by_token(db, token)
    iv = _interview(db, app)
    svc.complete(db, iv)
    db.commit()  # the worker must see the finished interview
    enqueue(evaluate_interview, str(iv.id))
    return svc.candidate_view(app, iv)


@router.post("/track/{token}/withdraw")
def withdraw(token: str, db: Session = Depends(get_db)):
    from ..models import ApplicationEvent
    app = _by_token(db, token)
    if app.status in FINAL:
        raise HTTPException(409, "This application is already closed")
    db.add(ApplicationEvent(application_id=app.id, from_status=app.status, to_status="withdrawn",
                            actor_kind="candidate", reason="withdrawn by candidate"))
    app.status = "withdrawn"
    db.flush()
    refresh_shortlist(db, app.job, reason="withdrawal")
    return tracking_view(app)


@router.post("/track/{token}/human-review")
def human_review(token: str, request: Request, db: Session = Depends(get_db)):
    """Right to human intervention (GDPR art. 22): flags the application and opens a request."""
    app = _by_token(db, token)
    if not app.human_review_requested:
        app.human_review_requested = True
        open_dsr(db, "human_review", app.applicant.email, applicant_id=app.applicant_id, application_id=app.id)
        owner = db.get(User, app.job.created_by) if app.job.created_by else None
        if owner:
            emailer.send(owner.email, f"Demande de revue humaine / human review requested: {app.job.title}",
                         f"{get_settings().public_url}/recruiter/applications/{app.id}")
    return tracking_view(app)


@router.get("/track/{token}/export")
def export(token: str, db: Session = Depends(get_db)):
    app = _by_token(db, token)
    audit.log(db, "gdpr.export", actor_label=app.applicant.email, resource=f"applicant:{app.applicant_id}")
    return export_person(db, [app.applicant_id])


@router.post("/track/{token}/erase")
def erase(token: str, db: Session = Depends(get_db)):
    app = _by_token(db, token)
    req = open_dsr(db, "erasure", app.applicant.email, applicant_id=app.applicant_id, application_id=app.id)
    report = erase_application(db, app)
    req.status, req.completed_at, req.report = "done", now(), report
    audit.log(db, "gdpr.erasure_done", actor_label="candidate", resource=f"dsr:{req.id}", payload=report)
    return {"ok": True, "report": report}


# ------------------------------------------------------------------ unsubscribe (optional e-mail only)
def _unsub_email(token: str) -> str:
    from ..security import read_unsub_token
    email = read_unsub_token(token)
    if email is None:
        raise HTTPException(404, "This link is invalid")
    return email


def _mask(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}{'*' * max(1, len(name) - 1)}@{domain}"


@router.get("/unsubscribe/{token}")
def unsubscribe_get(token: str, db: Session = Depends(get_db)):
    email = _unsub_email(token)
    return {"email": _mask(email), "unsubscribed": db.scalar(select(EmailSuppression.id).where(EmailSuppression.email == email)) is not None}


@router.post("/unsubscribe/{token}")
def unsubscribe_post(token: str, db: Session = Depends(get_db)):
    """Stops every optional e-mail to this address (digests, reminders, alerts). Verification, security and decision
    e-mails about an application are still sent. Idempotent."""
    email = _unsub_email(token)
    if db.scalar(select(EmailSuppression.id).where(EmailSuppression.email == email)) is None:
        db.add(EmailSuppression(email=email))
    for user in db.scalars(select(User).where(func.lower(User.email) == email)):
        alert = db.scalar(select(JobAlert).where(JobAlert.user_id == user.id))
        if alert and alert.enabled:
            alert.enabled = alert.instant = False
            record_consent(db, "alerts", False, user_id=user.id)
    return {"email": _mask(email), "unsubscribed": True}


@router.post("/unsubscribe/{token}/resubscribe")
def unsubscribe_undo(token: str, db: Session = Depends(get_db)):
    """Undo by mistake. Job alerts stay off until the candidate turns them on again in their profile."""
    email = _unsub_email(token)
    row = db.scalar(select(EmailSuppression).where(EmailSuppression.email == email))
    if row:
        db.delete(row)
    return {"email": _mask(email), "unsubscribed": False}
