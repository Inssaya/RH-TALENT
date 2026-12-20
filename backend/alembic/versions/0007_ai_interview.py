"""AI interview tables, hybrid score columns

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.add_column("scores", sa.Column("cv_total", sa.Float(), nullable=True))
    op.add_column("scores", sa.Column("interview_total", sa.Float(), nullable=True))
    op.create_table(
        "interviews",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("application_id", sa.UUID(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("invited_by", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("consent_interview", sa.Boolean(), nullable=False),
        sa.Column("consent_training", sa.Boolean(), nullable=False),
        sa.Column("question_source", sa.String(10), nullable=False),
        sa.Column("model_id", sa.String(80), nullable=False),
        sa.Column("prompt_version", sa.String(40), nullable=False),
        sa.Column("invited_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "interview_questions",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("interview_id", sa.UUID(), sa.ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("target_type", sa.String(20), nullable=False),
        sa.Column("target_id", sa.String(80), nullable=False),
        sa.Column("target_label", sa.String(300), nullable=False),
        sa.Column("cv_state", sa.String(10), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
    )
    op.create_index("ix_interview_questions_interview_id", "interview_questions", ["interview_id"])
    op.create_table(
        "interview_answers",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("question_id", sa.UUID(), sa.ForeignKey("interview_questions.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "answer_evaluations",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("answer_id", sa.UUID(), sa.ForeignKey("interview_answers.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("correctness", sa.Float(), nullable=False),
        sa.Column("completeness", sa.Float(), nullable=False),
        sa.Column("depth", sa.Float(), nullable=False),
        sa.Column("practical", sa.Boolean(), nullable=False),
        sa.Column("evidence", JSONB, nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("flags", JSONB, nullable=False),
        sa.Column("model_id", sa.String(80), nullable=False),
        sa.Column("prompt_version", sa.String(40), nullable=False),
        sa.Column("rubric_version", sa.String(40), nullable=False),
        sa.Column("ml_label", sa.String(10), nullable=False),
        sa.Column("ml_confidence", sa.Float(), nullable=True),
        sa.Column("ml_model_version", sa.String(40), nullable=False),
        sa.Column("recruiter_rating", sa.Float(), nullable=True),
        sa.Column("recruiter_comment", sa.Text(), nullable=False),
        sa.Column("recruiter_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("rated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "answer_feedback",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("application_id", sa.UUID(), nullable=True),
        sa.Column("candidate_ref", sa.String(16), nullable=False),
        sa.Column("question_id", sa.UUID(), nullable=True),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("ai_prediction", JSONB, nullable=False),
        sa.Column("recruiter_rating", sa.Float(), nullable=False),
        sa.Column("job_category", sa.String(40), nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("model_version", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_answer_feedback_application_id", "answer_feedback", ["application_id"])


def downgrade() -> None:
    for t in ("answer_feedback", "answer_evaluations", "interview_answers", "interview_questions", "interviews"):
        op.drop_table(t)
    op.drop_column("scores", "interview_total")
    op.drop_column("scores", "cv_total")
