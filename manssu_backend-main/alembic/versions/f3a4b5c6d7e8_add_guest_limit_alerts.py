"""add_guest_limit_alerts

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-12-09 00:00:00.000000

Which guest limit alerts (approaching, reached) were already sent.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "f3a4b5c6d7e8"
down_revision: Union[str, None] = "e2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "guest_limit_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("level", sa.String(length=20), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_guest_limit_alerts_user_id", "guest_limit_alerts", ["user_id"])
    op.create_index("idx_guest_limit_alerts_level", "guest_limit_alerts", ["user_id", "level"], unique=True)
    op.execute("ALTER TABLE guest_limit_alerts ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("guest_limit_alerts")
