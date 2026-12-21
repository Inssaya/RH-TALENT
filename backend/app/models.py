"""Data model. Personal data is never soft-deleted: erasure is real (see app/gdpr.py)."""
import uuid
from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

EMB_DIM = 1024


def now() -> datetime:
    return datetime.now(UTC)


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def fk(target: str, **kw) -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete=kw.pop("ondelete", "CASCADE")), **kw)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(20))  # candidate | recruiter | platform_admin
    locale: Mapped[str] = mapped_column(String(5), default="fr")
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | suspended
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    totp_pending_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)  # not active until confirmed
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reset_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    reset_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    memberships: Mapped[list["Membership"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(220), unique=True, index=True)
    sector: Mapped[str] = mapped_column(String(120), default="")
    size: Mapped[str] = mapped_column(String(40), default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    country: Mapped[str] = mapped_column(String(80), default="")
    website: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | suspended
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "organization_id"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    role: Mapped[str] = mapped_column(String(20), default="recruiter")  # recruiter | org_admin
    user: Mapped[User] = relationship(back_populates="memberships")
    organization: Mapped[Organization] = relationship()


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id", index=True)
    slug: Mapped[str] = mapped_column(String(260), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|published|closed|suspended
    title: Mapped[str] = mapped_column(String(200), default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    country: Mapped[str] = mapped_column(String(80), default="")
    remote: Mapped[str] = mapped_column(String(20), default="onsite")
    contract_type: Mapped[str] = mapped_column(String(40), default="")
    current_version: Mapped[int] = mapped_column(Integer, default=0)
    blind_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    # shortlist policy (never a constant in business code)
    sl_mode: Mapped[str] = mapped_column(String(20), default="TOP_N")  # TOP_N | THRESHOLD | TOP_N_FLOOR
    sl_n: Mapped[int] = mapped_column(Integer, default=10)
    sl_threshold: Mapped[float] = mapped_column(Float, default=65.0)
    sl_cap: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weights: Mapped[dict] = mapped_column(JSONB, default=dict)
    weights_version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    organization: Mapped[Organization] = relationship()
    versions: Mapped[list["JobVersion"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="JobVersion.number"
    )
class ExternalJob(Base):
    __tablename__ = "external_jobs"
    id: Mapped[uuid.UUID] = pk()
    slug: Mapped[str] = mapped_column(String(260), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    company_name: Mapped[str] = mapped_column(String(200), default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    country: Mapped[str] = mapped_column(String(80), default="")
    remote: Mapped[str] = mapped_column(String(20), default="onsite")
    contract_type: Mapped[str] = mapped_column(String(40), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    skills: Mapped[list] = mapped_column(JSONB, default=list)
    source_name: Mapped[str] = mapped_column(String(80), default="")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    dedup_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    embedding = mapped_column(Vector(EMB_DIM), nullable=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    # Last time a crawl/search saw this posting still online. Drives expiry (fetched_at stays "first seen").
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    # Hash of fold(title|company|city): the same offer published on two sites shows once.
    content_key: Mapped[str] = mapped_column(String(40), default="", index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | expired
    __table_args__ = (
        Index("ix_external_jobs_emb", "embedding", postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
    )


class ScrapeRun(Base):
    """One run of a site scraper: what it found, so a layout change shows up as a warning in the admin panel."""
    __tablename__ = "scrape_runs"
    id: Mapped[uuid.UUID] = pk()
    site: Mapped[str] = mapped_column(String(40), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | ok | warn | failed
    stats: Mapped[dict] = mapped_column(JSONB, default=dict)
    note: Mapped[str] = mapped_column(Text, default="")


class JobVersion(Base):
    """Immutable snapshot of the job template. Scores always reference a version."""
    __tablename__ = "job_versions"
    __table_args__ = (
        UniqueConstraint("job_id", "number"),
        Index("ix_job_versions_emb", "embedding", postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
    )
    id: Mapped[uuid.UUID] = pk()
    job_id: Mapped[uuid.UUID] = fk("jobs.id", index=True)
    number: Mapped[int] = mapped_column(Integer)
    draft: Mapped[dict] = mapped_column(JSONB)
    embedding = mapped_column(Vector(EMB_DIM), nullable=True)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    job: Mapped[Job] = relationship(back_populates="versions")


class Applicant(Base):
    __tablename__ = "applicants"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    locale: Mapped[str] = mapped_column(String(5), default="fr")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"
    __table_args__ = (
        Index("ix_profiles_emb", "embedding", postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", unique=True)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    embedding = mapped_column(Vector(EMB_DIM), nullable=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    visible_to_recruiters: Mapped[bool] = mapped_column(Boolean, default=False)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[uuid.UUID] = pk()
    owner_user_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="CASCADE", nullable=True)
    storage_key: Mapped[str] = mapped_column(String(300))
    filename: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    av_status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|clean|infected|skipped
    # parsed output
    text: Mapped[str] = mapped_column(Text, default="")
    lang: Mapped[str] = mapped_column(String(5), default="")
    method: Mapped[str] = mapped_column(String(30), default="")  # native | ocr-mistral | ocr-tesseract
    quality: Mapped[float] = mapped_column(Float, default=0.0)
    flags: Mapped[dict] = mapped_column(JSONB, default=dict)  # hidden_text, injection, ...
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("job_id", "applicant_id"),)
    id: Mapped[uuid.UUID] = pk()
    job_id: Mapped[uuid.UUID] = fk("jobs.id", index=True)
    applicant_id: Mapped[uuid.UUID] = fk("applicants.id", index=True)
    document_id: Mapped[uuid.UUID | None] = fk("documents.id", ondelete="SET NULL", nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)
    source: Mapped[str] = mapped_column(String(20), default="public")  # public | one_click | invitation
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    human_review_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    opened_by_recruiter: Mapped[bool] = mapped_column(Boolean, default=False)
    profile: Mapped[dict] = mapped_column(JSONB, default=dict)  # frozen profile snapshot
    embedding = mapped_column(Vector(EMB_DIM), nullable=True)
    processing: Mapped[str] = mapped_column(String(20), default="queued")  # queued|processing|scored|failed
    processing_error: Mapped[str] = mapped_column(Text, default="")
    magic_token_hash: Mapped[str] = mapped_column(String(64), index=True, default="")
    magic_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pending_rejection_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str] = mapped_column(String(60), default="")
    rejection_message: Mapped[str] = mapped_column(Text, default="")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    scored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    job: Mapped[Job] = relationship()
    applicant: Mapped[Applicant] = relationship()
    document: Mapped[Document | None] = relationship()
    score: Mapped["Score | None"] = relationship(
        back_populates="application", uselist=False, cascade="all, delete-orphan"
    )


class Score(Base):
    """Current score of an application for the current job version."""
    __tablename__ = "scores"
    __table_args__ = (Index("ix_scores_job_total", "job_id", "total"),)
    id: Mapped[uuid.UUID] = pk()
    application_id: Mapped[uuid.UUID] = fk("applications.id", unique=True)
    job_id: Mapped[uuid.UUID] = fk("jobs.id")
    job_version: Mapped[int] = mapped_column(Integer)
    total: Mapped[float] = mapped_column(Float)  # 0..100
    subscores: Mapped[dict] = mapped_column(JSONB)
    detail: Mapped[dict] = mapped_column(JSONB)  # skills, requirement assessments, knockouts, explanation
    knockout_failed: Mapped[bool] = mapped_column(Boolean, default=False)
    provisional: Mapped[bool] = mapped_column(Boolean, default=False)  # degraded mode
    flags: Mapped[list] = mapped_column(JSONB, default=list)
    weights_version: Mapped[int] = mapped_column(Integer, default=1)
    # Set once an AI interview has been evaluated: `total` is then the hybrid score, `cv_total` the CV-only score
    # (after the requirement rule engine), `interview_total` the interview sub-score on 0..100.
    cv_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    interview_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(40), default="")
    model_id: Mapped[str] = mapped_column(String(80), default="")
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    application: Mapped[Application] = relationship(back_populates="score")


class ShortlistSnapshot(Base):
    __tablename__ = "shortlist_snapshots"
    id: Mapped[uuid.UUID] = pk()
    job_id: Mapped[uuid.UUID] = fk("jobs.id", index=True)
    policy: Mapped[dict] = mapped_column(JSONB)
    members: Mapped[list] = mapped_column(JSONB)
    below: Mapped[list] = mapped_column(JSONB)
    review_lane: Mapped[list] = mapped_column(JSONB)
    cutoff_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    diff: Mapped[dict] = mapped_column(JSONB, default=dict)
    notes: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ApplicationEvent(Base):
    __tablename__ = "application_events"
    id: Mapped[uuid.UUID] = pk()
    application_id: Mapped[uuid.UUID] = fk("applications.id", index=True)
    from_status: Mapped[str] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    actor_kind: Mapped[str] = mapped_column(String(20))  # human | system | candidate
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Feedback(Base):
    __tablename__ = "feedback"
    id: Mapped[uuid.UUID] = pk()
    application_id: Mapped[uuid.UUID] = fk("applications.id", index=True)
    recruiter_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    type: Mapped[str] = mapped_column(String(40))  # should_be_in | should_be_out | requirement_wrong
    comment: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    id: Mapped[uuid.UUID] = pk()
    applicant_id: Mapped[uuid.UUID | None] = fk("applicants.id", nullable=True, index=True)
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(40))  # application | talent_pool | alerts
    notice_version: Mapped[str] = mapped_column(String(20))
    granted: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class DataSubjectRequest(Base):
    __tablename__ = "data_subject_requests"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(320), index=True)
    applicant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    application_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    type: Mapped[str] = mapped_column(String(30))  # access | erasure | human_review
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | done | rejected
    note: Mapped[str] = mapped_column(Text, default="")
    report: Mapped[dict] = mapped_column(JSONB, default=dict)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditEvent(Base):
    """Append-only, hash-chained audit log."""
    __tablename__ = "audit_events"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    actor_label: Mapped[str] = mapped_column(String(320), default="")
    action: Mapped[str] = mapped_column(String(60), index=True)
    resource: Mapped[str] = mapped_column(String(120), default="")
    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    ip_trunc: Mapped[str] = mapped_column(String(45), default="")
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64), default="")
    hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LlmCall(Base):
    """AI supervision: one row per provider call (cost, latency, degraded mode)."""
    __tablename__ = "llm_calls"
    id: Mapped[uuid.UUID] = pk()
    kind: Mapped[str] = mapped_column(String(40), index=True)
    model: Mapped[str] = mapped_column(String(80))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    degraded: Mapped[bool] = mapped_column(Boolean, default=False)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class JobAlert(Base):
    __tablename__ = "job_alerts"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    instant: Mapped[bool] = mapped_column(Boolean, default=False)  # also e-mail right when a matching job is published
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmailSuppression(Base):
    """Addresses that opted out of optional e-mail (digests, reminders, alerts). Kept after account erasure on purpose:
    forgetting the opt-out would mean e-mailing someone who said stop. Transactional mail is not affected."""
    __tablename__ = "email_suppressions"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    reason: Mapped[str] = mapped_column(String(30), default="unsubscribe")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class EmailLog(Base):
    """One row per optional e-mail sent; (kind, key) is unique so a retried task can never send the same mail twice."""
    __tablename__ = "email_log"
    __table_args__ = (UniqueConstraint("kind", "key"),)
    id: Mapped[uuid.UUID] = pk()
    kind: Mapped[str] = mapped_column(String(40))
    key: Mapped[str] = mapped_column(String(200))
    recipient: Mapped[str] = mapped_column(String(320), index=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Interview(Base):
    """Gap-driven AI screening interview. Triggered by a recruiter, answered by the candidate, rated by an LLM
    rubric (and a small ML model as a second opinion), confirmed or corrected by the recruiter."""
    __tablename__ = "interviews"
    id: Mapped[uuid.UUID] = pk()
    application_id: Mapped[uuid.UUID] = fk("applications.id", unique=True)
    status: Mapped[str] = mapped_column(String(20), default="invited")  # invited|started|completed|evaluated|expired
    language: Mapped[str] = mapped_column(String(5), default="en")  # en | fr
    invited_by: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    consent_interview: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent_training: Mapped[bool] = mapped_column(Boolean, default=False)  # may the answers be reused to improve the tool
    question_source: Mapped[str] = mapped_column(String(10), default="template")  # llm | template
    model_id: Mapped[str] = mapped_column(String(80), default="")
    prompt_version: Mapped[str] = mapped_column(String(40), default="")
    invited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # one question at a time: index of the question being answered; leaving the page ends the interview
    current_index: Mapped[int] = mapped_column(Integer, default=0)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_reason: Mapped[str] = mapped_column(String(20), default="")  # submitted | left
    questions: Mapped[list["InterviewQuestion"]] = relationship(
        cascade="all, delete-orphan", order_by="InterviewQuestion.ordinal")


class InterviewQuestion(Base):
    __tablename__ = "interview_questions"
    id: Mapped[uuid.UUID] = pk()
    interview_id: Mapped[uuid.UUID] = fk("interviews.id", index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10))  # gap | shared
    target_type: Mapped[str] = mapped_column(String(20), default="")  # requirement | skill | experience | ""
    target_id: Mapped[str] = mapped_column(String(80), default="")
    target_label: Mapped[str] = mapped_column(String(300), default="")
    cv_state: Mapped[str] = mapped_column(String(10), default="")  # listed | missing: what the CV showed
    text: Mapped[str] = mapped_column(Text)
    answer: Mapped["InterviewAnswer | None"] = relationship(cascade="all, delete-orphan", uselist=False)


class InterviewAnswer(Base):
    __tablename__ = "interview_answers"
    id: Mapped[uuid.UUID] = pk()
    question_id: Mapped[uuid.UUID] = fk("interview_questions.id", unique=True)
    text: Mapped[str] = mapped_column(Text, default="")
    input_mode: Mapped[str] = mapped_column(String(10), default="text")  # text | voice
    # voice answers: the recording is kept (private storage) so the recruiter can listen; deleted with the application
    audio_key: Mapped[str] = mapped_column(String(300), default="")
    audio_mime: Mapped[str] = mapped_column(String(60), default="")
    audio_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    evaluation: Mapped["AnswerEvaluation | None"] = relationship(cascade="all, delete-orphan", uselist=False)


class AnswerEvaluation(Base):
    """Ratings of one answer: LLM/rules rubric, the ML second opinion, and the recruiter's confirmation."""
    __tablename__ = "answer_evaluations"
    id: Mapped[uuid.UUID] = pk()
    answer_id: Mapped[uuid.UUID] = fk("interview_answers.id", unique=True)
    source: Mapped[str] = mapped_column(String(10), default="rules")  # llm | rules
    correctness: Mapped[float] = mapped_column(Float, default=0.0)  # 0..5
    completeness: Mapped[float] = mapped_column(Float, default=0.0)
    depth: Mapped[float] = mapped_column(Float, default=0.0)
    practical: Mapped[bool] = mapped_column(Boolean, default=False)  # describes real hands-on experience
    evidence: Mapped[list] = mapped_column(JSONB, default=list)  # [{quote, verified}]
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=True)
    flags: Mapped[list] = mapped_column(JSONB, default=list)
    model_id: Mapped[str] = mapped_column(String(80), default="")
    prompt_version: Mapped[str] = mapped_column(String(40), default="")
    rubric_version: Mapped[str] = mapped_column(String(40), default="")
    ml_label: Mapped[str] = mapped_column(String(10), default="")  # weak | partial | strong
    ml_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    ml_model_version: Mapped[str] = mapped_column(String(40), default="")
    recruiter_rating: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0..5, overrides the AI rating
    recruiter_comment: Mapped[str] = mapped_column(Text, default="")
    recruiter_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    rated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AnswerFeedback(Base):
    """Training/validation record: what the AI predicted vs what the recruiter decided. Written only when the
    candidate gave the separate consent to reuse answers. No link to a person except an erasable application id."""
    __tablename__ = "answer_feedback"
    id: Mapped[uuid.UUID] = pk()
    application_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)  # no FK: erased with the application
    candidate_ref: Mapped[str] = mapped_column(String(16), default="")  # pseudonym
    question_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    question_text: Mapped[str] = mapped_column(Text, default="")
    answer_text: Mapped[str] = mapped_column(Text, default="")
    ai_prediction: Mapped[dict] = mapped_column(JSONB, default=dict)
    recruiter_rating: Mapped[float] = mapped_column(Float)
    job_category: Mapped[str] = mapped_column(String(40), default="")
    language: Mapped[str] = mapped_column(String(5), default="")
    model_version: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
