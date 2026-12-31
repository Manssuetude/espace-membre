"""em_api: DELETE on the work groups again, for the Activités commission (EM-071)

Revision ID: c5e7a9b1d3f4
Revises: b3d5f7a9c1e2
Create Date: 2027-01-01 10:00:00.000000

9e1f3a5c7b20 revoked DELETE on work_groups and work_group_members with the v1 admin of the
sessions. EM-071 gives the work groups to the members of a commission that holds
manage_session_plan (Activités), in the EM: a new draw replaces the groups, and a person who did
not come is taken out of their group. Both need DELETE again. Nothing else changes.

downgrade() revokes it again.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "c5e7a9b1d3f4"
down_revision: Union[str, None] = "b3d5f7a9c1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLE = "em_api"
TABLES = "public.work_groups, public.work_group_members"


def grant_statements() -> list[str]:
    """Also used by tests/conftest.py, after the revokes of 9e1f3a5c7b20 and b3d5f7a9c1e2."""
    return [f"GRANT DELETE ON {TABLES} TO {ROLE}"]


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
    op.execute(_if_role(grant_statements()))


def downgrade() -> None:
    op.execute(_if_role([f"REVOKE DELETE ON {TABLES} FROM {ROLE}"]))
