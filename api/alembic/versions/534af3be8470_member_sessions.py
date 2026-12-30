"""member_sessions: login sessions of the EM, a real logout (EM-008)

Revision ID: 534af3be8470
Revises: 27ec4af28567
Create Date: 2026-12-30 00:00:00.000000

Decision of 30/12/2026: the schema public, frozen at lot 0, gains one table, on the
model of bureau.login_sessions in the EB. One row per login, i.e. per device. The
JWT carries the session id (claim "sid") and is refused once the session is
revoked (logout of that device, suspension), past expires_at (the JWT expiry,
7 days) or idle for 24 hours. Documented in docs/schema-workspace/ (same PR).

- No token in the table: the JWT is signed with SECRET_KEY, so a session id read
  from the database cannot be turned into a valid token.
- RLS enabled without policy, like every table of public (em_api bypasses it).
- updated_at kept by public.set_updated_at(), like the other tables.
- em_api: SELECT, INSERT, UPDATE (open, touch, revoke) and DELETE (daily cron:
  sessions ended for more than 30 days). No TRUNCATE, no DDL.
- Tokens issued before this migration have no sid: they are refused, members log
  in again once (accepted on 30/12).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "534af3be8470"
down_revision: Union[str, None] = "27ec4af28567"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLE = "em_api"
TABLE = "member_sessions"

# Rights of em_api on the new table (qui_ecrit_quoi.csv: written by the EM). Read by
# tests/test_role_em_api.py and tests/conftest.py, next to the lists of 27ec4af28567.
EM_WRITE = (TABLE,)
EM_DELETE = (TABLE,)  # purge of ended sessions by the daily cron

# Same text as app/models/member_session.py (alembic check compares them).
TABLE_COMMENT = "Sessions de connexion de l'Espace Membre, une par appareil (EM-008). Le JWT porte l'id (claim sid). Écrite par : EM."


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("expires_at > created_at", name="ck_member_sessions_expires_after_created"),
        comment=TABLE_COMMENT,
    )
    # FK and suspension (all sessions of a member), check of open sessions, cron purge.
    op.create_index("ix_member_sessions_user_id", TABLE, ["user_id"])
    op.create_index(
        "ix_member_sessions_active_user", TABLE, ["user_id"], postgresql_where=sa.text("revoked_at IS NULL")
    )
    op.create_index("ix_member_sessions_expires_at", TABLE, ["expires_at"])

    op.execute(f"ALTER TABLE public.{TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE TRIGGER trg_{TABLE}_updated_at BEFORE UPDATE ON public.{TABLE} "
        "FOR EACH ROW EXECUTE FUNCTION public.set_updated_at()"
    )

    op.execute(f"GRANT SELECT, INSERT, UPDATE ON public.{TABLE} TO {ROLE}")
    op.execute(f"GRANT DELETE ON public.{TABLE} TO {ROLE}")


def downgrade() -> None:
    op.execute(f"REVOKE ALL ON public.{TABLE} FROM {ROLE}")
    op.drop_table(TABLE)  # indexes and trigger go with the table
