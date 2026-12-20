"""scrape runs, external job last_seen_at and content_key

Revision ID: 0006
Revises: 8221e2b938ae
Create Date: 2026-12-19
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "8221e2b938ae"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("external_jobs", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("external_jobs", sa.Column("content_key", sa.String(length=40), nullable=False, server_default=""))
    op.execute("UPDATE external_jobs SET last_seen_at = fetched_at")
    op.alter_column("external_jobs", "last_seen_at", nullable=False)
    op.alter_column("external_jobs", "content_key", server_default=None)
    op.create_index("ix_external_jobs_content_key", "external_jobs", ["content_key"])

    # Backfill the cross-site duplicate key for rows saved before this migration.
    from app.ai.external_jobs import content_key
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, title, company_name, city FROM external_jobs")).all()
    for rid, title, company, city in rows:
        bind.execute(sa.text("UPDATE external_jobs SET content_key = :k WHERE id = :i"),
                     {"k": content_key(title, company, city), "i": rid})

    op.create_table(
        "scrape_runs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("site", sa.String(length=40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scrape_runs_site", "scrape_runs", ["site"])
    op.create_index("ix_scrape_runs_started_at", "scrape_runs", ["started_at"])


def downgrade() -> None:
    op.drop_table("scrape_runs")
    op.drop_index("ix_external_jobs_content_key", table_name="external_jobs")
    op.drop_column("external_jobs", "content_key")
    op.drop_column("external_jobs", "last_seen_at")
