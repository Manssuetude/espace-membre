"""add_guest_decisions

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-12-09 00:00:00.000000

Validation or refusal of a guest by the Integration commission.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "e2f3a4b5c6d7"
down_revision: Union[str, None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "guest_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision", sa.String(length=10), nullable=False),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=False, server_default=sa.text("timezone('utc', clock_timestamp())")),
        sa.Column("reason", sa.Text(), nullable=True),
    )
    op.create_index("ix_guest_decisions_user_id", "guest_decisions", ["user_id"])
    op.execute("ALTER TABLE guest_decisions ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("guest_decisions")
