"""add_form_acceptances

Revision ID: c6d7e8f9a0b1
Revises: b5c6d7e8f9a0
Create Date: 2026-12-09 00:00:00.000000

Acceptances of the required forms (image rights), kept per version with their date.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "c6d7e8f9a0b1"
down_revision: Union[str, None] = "b5c6d7e8f9a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "form_acceptances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("form_key", sa.String(length=50), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("accepted_at", sa.DateTime(), nullable=False, server_default=sa.text("timezone('utc', clock_timestamp())")),
    )
    op.create_index("ix_form_acceptances_user_id", "form_acceptances", ["user_id"])
    op.create_index("idx_form_acceptances_unique", "form_acceptances", ["user_id", "form_key", "version"], unique=True)
    op.execute("ALTER TABLE form_acceptances ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("form_acceptances")
