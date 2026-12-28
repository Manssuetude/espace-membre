"""enable rls on all remaining public tables (EM-007)

Revision ID: e0839111506f
Revises: d8e9f0a1b2c3
Create Date: 2026-12-28 00:00:00.000000

Row Level Security is already enabled on every table of public in dev and in
production (done by hand in Supabase in the v1), but 27 tables had no
migration enabling it: a database built from the migrations alone (CI, a
developer's local base, the disposable copy used to rehearse the go-live)
left them open to Supabase's PostgREST API (anon and authenticated roles).

This revision enables RLS on those 27 tables, so that after
`alembic upgrade head` no table of public has relrowsecurity = false. It
takes up the intent of the old PR #3 (revision 60088fd4ce6d), which did the
same for six tables.

- ENABLE ROW LEVEL SECURITY is idempotent: on a table where RLS is already
  active (dev, production) it changes nothing.
- No policy is created and no privilege is changed. The API connects as the
  table owner, which bypasses RLS: the app is unaffected. Without a policy,
  PostgREST roles are denied everything (default deny).
- downgrade() does nothing on purpose: disabling RLS would reopen the tables
  to the PostgREST API, and on dev and production RLS was active before this
  revision anyway.

Rule from now on (README, section « Migrations »): every new table of public
enables RLS in the migration that creates it.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "e0839111506f"
down_revision: Union[str, None] = "d8e9f0a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Tables of public that no earlier migration put under RLS (checked on a blank
# Postgres after upgrading to d8e9f0a1b2c3).
TABLES = [
    "activity_templates",
    "alembic_version",
    "book_loans",
    "books",
    "commissions",
    "feedbacks",
    "invitation_requests",
    "locations",
    "otps",
    "poll_options",
    "poll_votes",
    "polls",
    "questionnaire_answers",
    "questionnaire_options",
    "questionnaire_questions",
    "questionnaire_responses",
    "questionnaires",
    "resources",
    "session_invites",
    "session_objectives",
    "session_registrations",
    "sessions",
    "theme_proposal_windows",
    "themes",
    "users",
    "work_group_members",
    "work_groups",
]


def upgrade() -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    # Intentionally a no-op: see the module docstring.
    pass
