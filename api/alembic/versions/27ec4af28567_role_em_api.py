"""role em_api: connection role of the EM API, rights from qui_ecrit_quoi.csv (EM-065)

Revision ID: 27ec4af28567
Revises: 7473bf3a658f
Create Date: 2026-12-28 00:00:00.000000

The EM API stops connecting as postgres (which can do anything, DDL included) and
uses em_api, whose rights follow docs/schema-workspace/qui_ecrit_quoi.csv. Same
model as eb_api in the EB repo (decision 0012 of Espace-Bureau).

- login bypassrls: RLS is enabled without policy on every table of public. It
  stops the Supabase data API (anon, authenticated); em_api goes through it, its
  rights are limited table by table. No RLS policy is created.
- No password in this file: it is set by hand once the migration is applied
  (README, section « Migrations »).
- No right at all on bureau and tresorerie: those schemas belong to the EB. The
  4 Trésorerie / Bureau views read by the EM are granted by an EB migration.
- No TRUNCATE, no DDL. DELETE only where the code deletes rows today.
- V1_ADMIN_* blocks: the v1 admin screens still live in the EM until EM-026 and
  write tables the EB owns in v2. EM-026 revokes those rights.
- The role is cluster-wide: it is created only if missing (local test databases
  share it). downgrade() revokes this database's rights and drops the role only
  when nothing else depends on it.

Rule from now on (README, « Migrations »): a migration that creates a table of
public grants em_api its rights in the same migration, per qui_ecrit_quoi.csv.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "27ec4af28567"
down_revision: Union[str, None] = "7473bf3a658f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLE = "em_api"

# Tables of public written by the EM (qui_ecrit_quoi.csv, « Écrite par » = EM).
# activity_templates, session_objectives, work_groups, work_group_members: EM since 2026-12-28.
V2_WRITE = (
    "activity_templates", "session_objectives", "work_groups", "work_group_members",
    "invitation_requests", "commission_applications", "poll_votes",
    "questionnaire_responses", "questionnaire_answers", "themes",
    "books", "book_requests", "book_loans", "book_wishlist_items", "book_notifications",
    "award_nominations", "award_votes", "users", "otps", "session_registrations",
    "resources", "feedbacks", "member_consents", "session_attendances", "resource_reads",
    "event_registrations", "announcement_reads", "notifications", "notification_preferences",
    "push_subscriptions", "email_daily_counters", "calendar_feeds",
    "taskforces", "taskforce_members", "taskforce_tasks",
)

# Tables and views of public the EM only reads.
# guest_limit_exceptions: read through the view guest_invitation_counts (security_invoker).
# alembic_version: written by migrations (postgres), only read by the API.
V2_READ = (
    "alembic_version",
    "locations", "polls", "poll_questions", "poll_options",
    "questionnaires", "questionnaire_questions", "questionnaire_options",
    "theme_proposal_windows", "award_categories", "award_candidates", "award_settings",
    "award_winners", "user_award_wins", "commissions", "commission_members", "sessions",
    "session_invites", "commission_permissions", "attendance_windows", "events",
    "announcements", "announcement_targets", "projects", "project_milestones",
    "governance_documents", "guest_limit_exceptions",
    "active_members", "member_current_consents", "directory_members", "guest_invitation_counts",
)

# DELETE needed by member actions (v2).
V2_DELETE = (
    "otps",                   # cleanup of codes older than 24 hours (EM-007)
    "session_registrations",  # unregister from a session
    "poll_votes",             # change one's vote
    "award_nominations",      # withdraw a nomination
    "books",                  # owner deletes a listing
    "book_wishlist_items",    # delete a wishlist item
)

# ---- Transitional, until EM-026: v1 admin screens still in the EM --------------
# INSERT, UPDATE on tables the EB writes in v2 (SELECT comes from V2_READ).
# sessions is also updated by a member action today (registered counter).
V1_ADMIN_WRITE = (
    "sessions", "session_invites", "locations", "commissions", "commission_members",
    "polls", "poll_questions", "poll_options",
    "questionnaires", "questionnaire_questions", "questionnaire_options",
    "theme_proposal_windows", "award_categories", "award_candidates", "award_settings",
    "award_winners", "user_award_wins",
)

# DELETE by v1 admin actions, ORM cascades included.
V1_ADMIN_DELETE = (
    "themes", "sessions", "session_objectives", "work_groups", "work_group_members",
    "polls", "poll_questions", "poll_options",
    "questionnaires", "questionnaire_questions", "questionnaire_options",
    "questionnaire_responses", "questionnaire_answers",
    "commissions", "commission_members", "commission_applications",
    "locations", "activity_templates", "resources", "users", "feedbacks",
    "award_categories", "award_candidates", "award_winners", "award_votes", "user_award_wins",
)

# Sequences of tables the role inserts into.
V1_ADMIN_SEQUENCES = ("award_settings_id_seq",)


def _tables(names) -> str:
    return ", ".join(f"public.{name}" for name in names)


def grant_statements() -> list[str]:
    """Rights of em_api on public. Also used by tests/conftest.py to run the test
    suite connected as em_api (TEST_APP_DATABASE_URL)."""
    return [
        f"GRANT USAGE ON SCHEMA public TO {ROLE}",
        f"GRANT SELECT, INSERT, UPDATE ON {_tables(V2_WRITE)} TO {ROLE}",
        f"GRANT SELECT ON {_tables(V2_READ)} TO {ROLE}",
        f"GRANT DELETE ON {_tables(V2_DELETE)} TO {ROLE}",
        # Transitional, revoked by EM-026.
        f"GRANT INSERT, UPDATE ON {_tables(V1_ADMIN_WRITE)} TO {ROLE}",
        f"GRANT DELETE ON {_tables(V1_ADMIN_DELETE)} TO {ROLE}",
        f"GRANT USAGE, SELECT ON SEQUENCE {_tables(V1_ADMIN_SEQUENCES)} TO {ROLE}",
    ]


def upgrade() -> None:
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROLE}') THEN
                CREATE ROLE {ROLE} WITH LOGIN BYPASSRLS NOINHERIT NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 20;
            END IF;
        END
        $$
    """)
    op.execute(f"COMMENT ON ROLE {ROLE} IS 'Connexion de l''API Espace Membre (EM-065). Droits : qui_ecrit_quoi.csv. Jamais postgres.'")
    # A blocked query does not keep a pooler connection.
    op.execute(f"ALTER ROLE {ROLE} SET statement_timeout = '15s'")
    op.execute(f"ALTER ROLE {ROLE} SET idle_in_transaction_session_timeout = '30s'")

    for statement in grant_statements():
        op.execute(statement)


def downgrade() -> None:
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {ROLE}")
    op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {ROLE}")
    op.execute(f"""
        DO $$
        BEGIN
            DROP ROLE IF EXISTS {ROLE};
        EXCEPTION WHEN dependent_objects_still_exist THEN
            RAISE NOTICE '{ROLE} garde des droits dans une autre base : rôle conservé';
        END
        $$
    """)
