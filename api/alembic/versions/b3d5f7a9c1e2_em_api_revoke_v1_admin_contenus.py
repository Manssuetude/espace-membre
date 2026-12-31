"""em_api: revoke the v1 admin rights of the Awards, themes and questionnaires (EM-026)

Revision ID: b3d5f7a9c1e2
Revises: 4c6e8a0b2d14
Create Date: 2026-12-31 23:00:00.000000

After 9e1f3a5c7b20 (sessions, presences, polls, rooms), EM-026 removed the admin of the Awards
(#103), of the themes and theme votes (#104) and of the questionnaires (#105). The Espace Bureau
writes those tables; no code of the EM does any more. This migration revokes only those rights
of 27ec4af28567 (V1_ADMIN_WRITE, V1_ADMIN_DELETE, V1_ADMIN_SEQUENCES).

Kept, because a route of the EM still needs them (test run as em_api):
- award_candidates (INSERT, UPDATE, DELETE): the member view of the Awards keeps the candidates
  of a category in step with the active commissions while nobody has voted;
- award_settings (UPDATE): the Awards cron marks an announcement as sent (mails off by default,
  AWARDS_CRON_EMAILS_ENABLED); the EM no longer inserts the row, the EB creates it;
- the v1 admin still in the EM: invitations (session_invites), resources, feedbacks, formats
  (activity_templates);
- DELETE on commission_applications: the member withdraws an application.

polls, poll_questions and poll_options lose INSERT and UPDATE: the last writer was the theme
vote poll (#104). Their DELETE went with 9e1f3a5c7b20.

downgrade() gives the rights back.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "b3d5f7a9c1e2"
down_revision: Union[str, None] = "4c6e8a0b2d14"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLE = "em_api"
# INSERT, UPDATE of 27ec4af28567 (V1_ADMIN_WRITE) that nothing uses any more.
REVOKED_WRITE = (
    "polls", "poll_questions", "poll_options",
    "questionnaires", "questionnaire_questions", "questionnaire_options",
    "theme_proposal_windows", "award_categories", "award_winners", "user_award_wins",
)
# INSERT only: award_settings keeps UPDATE (cron markers), see above.
REVOKED_INSERT = ("award_settings",)
# DELETE of 27ec4af28567 (V1_ADMIN_DELETE) that nothing uses any more.
REVOKED_DELETE = (
    "themes",
    "questionnaires", "questionnaire_questions", "questionnaire_options",
    "questionnaire_responses", "questionnaire_answers",
    "award_categories", "award_winners", "award_votes", "user_award_wins",
)
# Sequences of 27ec4af28567 (V1_ADMIN_SEQUENCES): only used to insert award_settings.
REVOKED_SEQUENCES = ("award_settings_id_seq",)


def _tables(names) -> str:
    return ", ".join(f"public.{name}" for name in names)


def revoke_statements() -> list[str]:
    """Also used by tests/conftest.py, after the grants of 27ec4af28567 and 9e1f3a5c7b20."""
    return [
        f"REVOKE INSERT, UPDATE ON {_tables(REVOKED_WRITE)} FROM {ROLE}",
        f"REVOKE INSERT ON {_tables(REVOKED_INSERT)} FROM {ROLE}",
        f"REVOKE DELETE ON {_tables(REVOKED_DELETE)} FROM {ROLE}",
        f"REVOKE USAGE, SELECT ON SEQUENCE {_tables(REVOKED_SEQUENCES)} FROM {ROLE}",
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
        f"GRANT INSERT ON {_tables(REVOKED_INSERT)} TO {ROLE}",
        f"GRANT DELETE ON {_tables(REVOKED_DELETE)} TO {ROLE}",
        f"GRANT USAGE, SELECT ON SEQUENCE {_tables(REVOKED_SEQUENCES)} TO {ROLE}",
    ]))
