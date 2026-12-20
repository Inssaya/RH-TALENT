"""e-mail automation: suppression list, send log, instant alerts, interview reminder

Revision ID: 0008
Revises: 0007
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: Union[str, Sequence[str], None] = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_suppressions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("reason", sa.String(30), nullable=False, server_default="unsubscribe"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_email_suppressions_email", "email_suppressions", ["email"], unique=True)
    op.create_table(
        "email_log",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("key", sa.String(200), nullable=False),
        sa.Column("recipient", sa.String(320), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("kind", "key"),
    )
    op.create_index("ix_email_log_recipient", "email_log", ["recipient"])
    op.add_column("job_alerts", sa.Column("instant", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("interviews", sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("interviews", "reminder_sent_at")
    op.drop_column("job_alerts", "instant")
    op.drop_table("email_log")
    op.drop_table("email_suppressions")
