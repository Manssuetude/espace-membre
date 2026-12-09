"""add_absence_alerts

Revision ID: d1e2f3a4b5c6
Revises: c0d1e2f3a4b5
Create Date: 2026-12-09 00:00:00.000000

Alerts raised after three consecutive absences, with a follow-up field.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, None] = "c0d1e2f3a4b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "absence_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("streak_key", sa.String(length=64), nullable=False),
        sa.Column("consecutive_absences", sa.Integer(), nullable=False),
        sa.Column("last_session_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("followed_up", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("followed_up_at", sa.DateTime(), nullable=True),
        sa.Column("followed_up_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("follow_up_note", sa.Text(), nullable=True),
    )
    op.create_index("ix_absence_alerts_user_id", "absence_alerts", ["user_id"])
    op.create_index("ix_absence_alerts_followed_up", "absence_alerts", ["followed_up"])
    op.create_index("idx_absence_alerts_streak", "absence_alerts", ["user_id", "streak_key"], unique=True)
    op.execute("ALTER TABLE absence_alerts ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("absence_alerts")
