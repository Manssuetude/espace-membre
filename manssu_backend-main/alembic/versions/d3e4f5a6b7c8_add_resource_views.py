"""add_resource_views

Revision ID: d3e4f5a6b7c8
Revises: c2d3e4f5a6b7
Create Date: 2026-12-09 00:00:00.000000

Openings of resources by members, for the admins' statistics.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "d3e4f5a6b7c8"
down_revision: Union[str, None] = "c2d3e4f5a6b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "resource_views",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("opened_at", sa.DateTime(), nullable=False, server_default=sa.text("timezone('utc', clock_timestamp())")),
    )
    op.create_index("idx_resource_views_resource", "resource_views", ["resource_id", "opened_at"])
    op.create_index("idx_resource_views_user", "resource_views", ["user_id", "opened_at"])
    op.execute("ALTER TABLE resource_views ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("resource_views")
