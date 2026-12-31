"""award_categories: one edition per year

Revision ID: 8d2f4b6a1e93
Revises: 3c7e1a9d2b40
Create Date: 2026-12-31 13:00:00.000000

The Awards run once a year. public.award_categories gains edition_year (integer, not
null, indexed): a prize belongs to the edition whose award_settings.edition_year has the
same year. The existing prizes are those of the 2026 edition.

The members only nominate and vote on the prizes of the edition in progress; the palmarès
and the trophies keep every edition, with its year. Documented in docs/schema-workspace/
(same PR).

award_settings is not changed: check before applying that its edition_year is 2026
(it is in dev). No change of RLS nor of rights: em_api has table-level rights
(27ec4af28567), the new column comes with them.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "8d2f4b6a1e93"
down_revision: Union[str, None] = "3c7e1a9d2b40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("award_categories", sa.Column("edition_year", sa.Integer(), nullable=True))
    op.execute("UPDATE award_categories SET edition_year = 2026")
    op.alter_column("award_categories", "edition_year", nullable=False)
    op.create_index("ix_award_categories_edition_year", "award_categories", ["edition_year"])


def downgrade() -> None:
    op.drop_index("ix_award_categories_edition_year", table_name="award_categories")
    op.drop_column("award_categories", "edition_year")
