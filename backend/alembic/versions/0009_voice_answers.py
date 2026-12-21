"""voice interview: audio + input mode on answers; one-question-at-a-time state and presence on interviews

Revision ID: 0009
Revises: 0008
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, Sequence[str], None] = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("interview_answers", sa.Column("input_mode", sa.String(10), nullable=False, server_default="text"))
    op.add_column("interview_answers", sa.Column("audio_key", sa.String(300), nullable=False, server_default=""))
    op.add_column("interview_answers", sa.Column("audio_mime", sa.String(60), nullable=False, server_default=""))
    op.add_column("interview_answers", sa.Column("audio_seconds", sa.Float(), nullable=True))
    op.add_column("interviews", sa.Column("current_index", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("interviews", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("interviews", sa.Column("ended_reason", sa.String(20), nullable=False, server_default=""))


def downgrade() -> None:
    for c in ("ended_reason", "last_seen_at", "current_index"):
        op.drop_column("interviews", c)
    for c in ("audio_seconds", "audio_mime", "audio_key", "input_mode"):
        op.drop_column("interview_answers", c)
