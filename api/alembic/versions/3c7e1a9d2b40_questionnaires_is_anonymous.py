"""questionnaires: anonymous or with the names, chosen by the creator

Revision ID: 3c7e1a9d2b40
Revises: fb121851d5d4
Create Date: 2026-12-31 12:00:00.000000

Decision of 31/12: the creator of a questionnaire (in the Espace Bureau) chooses whether
the answers are anonymous or with the names. The member sees it before answering.

public.questionnaires gains is_anonymous (boolean, not null, default true): the existing
questionnaires become anonymous. Documented in docs/schema-workspace/ (same PR).

No change of RLS nor of rights: em_api has table-level rights (27ec4af28567), the new
column comes with them.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "3c7e1a9d2b40"
down_revision: Union[str, None] = "fb121851d5d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "questionnaires",
        sa.Column("is_anonymous", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("questionnaires", "is_anonymous")
