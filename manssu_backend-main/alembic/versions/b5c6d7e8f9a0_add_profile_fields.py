"""add_profile_fields

Revision ID: b5c6d7e8f9a0
Revises: a4b5c6d7e8f9
Create Date: 2026-12-09 00:00:00.000000

Extended member profile: date of birth, emergency contact (Bureau only), job, social links,
field by field visibility, and the photo / video refusals.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "b5c6d7e8f9a0"
down_revision: Union[str, None] = "a4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("date_of_birth", sa.Date(), nullable=True))
    op.add_column("users", sa.Column("emergency_contact_name", sa.String(length=150), nullable=True))
    op.add_column("users", sa.Column("emergency_contact_phone", sa.String(length=30), nullable=True))
    op.add_column("users", sa.Column("job_title", sa.String(length=150), nullable=True))
    op.add_column("users", sa.Column("social_links", postgresql.JSONB(), nullable=True))
    op.add_column("users", sa.Column("field_visibility", postgresql.JSONB(), nullable=True))
    op.add_column("users", sa.Column("photo_refused", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("users", sa.Column("video_refused", sa.Boolean(), nullable=False, server_default="false"))


def downgrade() -> None:
    for column in (
        "video_refused", "photo_refused", "field_visibility", "social_links",
        "job_title", "emergency_contact_phone", "emergency_contact_name", "date_of_birth",
    ):
        op.drop_column("users", column)
