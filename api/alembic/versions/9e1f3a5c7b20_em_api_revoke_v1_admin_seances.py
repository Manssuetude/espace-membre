"""em_api: revoke the v1 admin rights that no code of the EM uses any more (EM-026)

Revision ID: 9e1f3a5c7b20
Revises: 5b7c9d1e3f20
Create Date: 2026-12-31 20:00:00.000000

27ec4af28567 gave em_api the V1_ADMIN_WRITE and V1_ADMIN_DELETE rights for the v1 admin screens,
until EM-026. EM-026 removed the admin of commissions (#57), then of sessions, presences, polls
and rooms (#92): no code of the EM writes those tables any more, and the Espace Bureau does it.
This migration revokes only those rights.

Kept, because a route of the EM still needs them (test run as em_api without any V1 right):
- the v1 admin still in the EM: Awards (award_settings, award_categories, award_candidates,
  award_winners, user_award_wins, award_votes), themes and the theme poll they create
  (themes, theme_proposal_windows, polls, poll_questions, poll_options), questionnaires,
  invitations (session_invites), resources, feedbacks, formats (activity_templates);
- a member action: removing a resource (EM-021, DELETE on resources);
- the first read of the Awards inserts the award_settings row when it is missing;
- DELETE on commission_applications: the member withdraws an application.
They go with the next steps of EM-026, domain by domain.

downgrade() gives the rights back.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "9e1f3a5c7b20"
down_revision: Union[str, None] = "5b7c9d1e3f20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLE = "em_api"
# INSERT, UPDATE of 27ec4af28567 (V1_ADMIN_WRITE) that nothing uses any more.
REVOKED_WRITE = ("sessions", "locations", "commissions", "commission_members")
# DELETE of 27ec4af28567 (V1_ADMIN_DELETE) that nothing uses any more.
REVOKED_DELETE = (
    "sessions", "session_objectives", "work_groups", "work_group_members",
    "polls", "poll_questions", "poll_options",
    "commissions", "commission_members", "locations", "users",
)


def _tables(names) -> str:
    return ", ".join(f"public.{name}" for name in names)


def revoke_statements() -> list[str]:
    """Also used by tests/conftest.py, after the grants of 27ec4af28567."""
    return [
        f"REVOKE INSERT, UPDATE ON {_tables(REVOKED_WRITE)} FROM {ROLE}",
        f"REVOKE DELETE ON {_tables(REVOKED_DELETE)} FROM {ROLE}",
    ]


def _if_role(statements: list[str]) -> str:
    body = "\n".join(f"        EXECUTE '{s}';" for s in statements)
    return f"""
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROLE}') THEN
{body}
        END IF;
    END
    $$;
    """


def upgrade() -> None:
    op.execute(_if_role(revoke_statements()))


def downgrade() -> None:
    op.execute(_if_role([
        f"GRANT INSERT, UPDATE ON {_tables(REVOKED_WRITE)} TO {ROLE}",
        f"GRANT DELETE ON {_tables(REVOKED_DELETE)} TO {ROLE}",
    ]))
