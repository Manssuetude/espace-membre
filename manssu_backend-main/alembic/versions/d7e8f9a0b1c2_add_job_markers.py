"""add_job_markers

Revision ID: d7e8f9a0b1c2
Revises: c6d7e8f9a0b1
Create Date: 2026-12-09 00:00:00.000000

Markers that keep two scheduled jobs idempotent: the séance whose media consent digest was
sent, and the last year a member was wished a happy birthday.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d7e8f9a0b1c2"
down_revision: Union[str, None] = "c6d7e8f9a0b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("media_digest_sent_at", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("last_birthday_mail_year", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "last_birthday_mail_year")
    op.drop_column("sessions", "media_digest_sent_at")
