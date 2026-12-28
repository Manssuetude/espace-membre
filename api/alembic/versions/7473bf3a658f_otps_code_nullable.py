"""otps.code nullable: login codes are stored hashed only (EM-007)

Revision ID: 7473bf3a658f
Revises: e0839111506f
Create Date: 2026-12-28 00:00:00.000000

Since EM-007 the API writes only otps.code_hash (HMAC-SHA256 of the code) and
leaves otps.code empty, so the column must accept NULL.

- No table is created: RLS is already enabled on otps (e0839111506f).
- Codes issued before the deploy have no code_hash and are never accepted
  again: users simply ask for a new code (accepted by the team).
- otps.code is not dropped and code_hash is not made NOT NULL here: the v1
  code may still run against a migrated database until it is retired. Both
  changes come in a later migration, after the v1 is retired.
- downgrade() fills empty codes with a placeholder that no user can type
  (codes are digits) before restoring NOT NULL.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "7473bf3a658f"
down_revision: Union[str, None] = "e0839111506f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.otps ALTER COLUMN code DROP NOT NULL")


def downgrade() -> None:
    op.execute("UPDATE public.otps SET code = 'hashed', used = true WHERE code IS NULL")
    op.execute("ALTER TABLE public.otps ALTER COLUMN code SET NOT NULL")
