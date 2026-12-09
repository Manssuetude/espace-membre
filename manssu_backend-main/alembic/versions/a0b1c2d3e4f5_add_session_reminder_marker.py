"""add_session_reminder_marker

Revision ID: a0b1c2d3e4f5
Revises: f9a0b1c2d3e4
Create Date: 2026-12-09 00:00:00.000000

Marks the séances whose day before reminder was sent, so the daily job never reminds twice.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a0b1c2d3e4f5"
down_revision: Union[str, None] = "f9a0b1c2d3e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("reminder_24h_sent_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("sessions", "reminder_24h_sent_at")
