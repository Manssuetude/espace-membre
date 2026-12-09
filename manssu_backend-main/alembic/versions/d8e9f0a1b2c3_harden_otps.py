"""harden_otps

Revision ID: d8e9f0a1b2c3
Revises: c7d8e9f0a1b2
Create Date: 2026-12-09 00:00:00.000000

OTP codes are now stored as keyed hashes (64 hex chars) instead of in clear, and each
OTP carries a failed attempt counter so it can be burnt after too many wrong guesses.
Existing rows hold clear text codes valid for 10 minutes at most: they are deleted
rather than migrated, so no clear code survives in the table.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d8e9f0a1b2c3"
down_revision: Union[str, None] = "c7d8e9f0a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM otps")
    op.drop_index("idx_otps_email_code", table_name="otps")
    op.drop_index("ix_otps_code", table_name="otps")
    op.alter_column("otps", "code", existing_type=sa.String(length=10), type_=sa.String(length=64))
    op.add_column("otps", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
    op.create_index("idx_otps_email_created", "otps", ["email", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_otps_email_created", table_name="otps")
    op.drop_column("otps", "attempts")
    # Hashes cannot be turned back into codes; pending OTPs are simply dropped
    op.execute("DELETE FROM otps")
    op.alter_column("otps", "code", existing_type=sa.String(length=64), type_=sa.String(length=10))
    op.create_index("ix_otps_code", "otps", ["code"], unique=False)
    op.create_index("idx_otps_email_code", "otps", ["email", "code"], unique=False)
