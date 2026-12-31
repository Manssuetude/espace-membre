"""EB-116: two leaders per commission (commission_members.lead_seat).

- commission_members.lead_seat: smallint, empty by default; 1 or 2 only for role = 'leader'
  (an empty seat of a leader counts as seat 1).
- uq_commission_members_active_role recreated on (commission_id, role, coalesce(lead_seat, 1)),
  same filter: two active leaders and one active vice per commission.
- Reprise of commissions.leader_id: for each commission whose leader_id has no active leader
  row, that row is created (lead_seat 1, or 2 when seat 1 is taken by another leader). If the
  person has an active row as member or vice, that row is closed and the leader row opened, as
  the EB does for a change of role. When both seats are taken, nothing is done (NOTICE).
- commissions.leader_id is kept (an EB migration reads it); dropped after the release.

Revision ID: 4c6e8a0b2d14
Revises: 9e1f3a5c7b20
"""
from typing import Sequence, Union

from alembic import op

revision: str = "4c6e8a0b2d14"
down_revision: Union[str, None] = "9e1f3a5c7b20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ACTIVE_ROLE_FILTER = "role IN ('leader','vice') AND left_at IS NULL"

REPRISE_SQL = """
DO $$
DECLARE
    c record;
    seat smallint;
BEGIN
    FOR c IN
        SELECT co.id, co.leader_id
        FROM public.commissions co
        JOIN public.users u ON u.id = co.leader_id
        WHERE NOT EXISTS (
            SELECT 1 FROM public.commission_members cm
            WHERE cm.commission_id = co.id AND cm.user_id = co.leader_id
              AND cm.role = 'leader' AND cm.left_at IS NULL
        )
        ORDER BY co.id
    LOOP
        SELECT s INTO seat FROM (VALUES (1::smallint), (2::smallint)) AS seats(s)
        WHERE NOT EXISTS (
            SELECT 1 FROM public.commission_members cm
            WHERE cm.commission_id = c.id AND cm.role = 'leader' AND cm.left_at IS NULL
              AND coalesce(cm.lead_seat, 1) = seats.s
        )
        ORDER BY s LIMIT 1;
        IF seat IS NULL THEN
            RAISE NOTICE 'EB-116 : commission % sans place de responsable libre, leader_id non repris', c.id;
            CONTINUE;
        END IF;
        UPDATE public.commission_members SET left_at = now()
        WHERE commission_id = c.id AND user_id = c.leader_id AND left_at IS NULL;
        INSERT INTO public.commission_members (id, commission_id, user_id, joined_at, role, lead_seat)
        VALUES (gen_random_uuid(), c.id, c.leader_id, now() AT TIME ZONE 'utc', 'leader', seat);
    END LOOP;
END
$$;
"""


def upgrade() -> None:
    op.execute("ALTER TABLE public.commission_members ADD COLUMN lead_seat smallint")
    op.execute(
        "ALTER TABLE public.commission_members ADD CONSTRAINT ck_commission_members_lead_seat "
        "CHECK (lead_seat IS NULL OR (role = 'leader' AND lead_seat IN (1, 2)))"
    )
    op.execute("DROP INDEX public.uq_commission_members_active_role")
    op.execute(
        "CREATE UNIQUE INDEX uq_commission_members_active_role ON public.commission_members "
        f"(commission_id, role, coalesce(lead_seat, 1)) WHERE {ACTIVE_ROLE_FILTER}"
    )
    op.execute(REPRISE_SQL)


def downgrade() -> None:
    # Fails while a commission has two active leaders: close one of them first. The rows of
    # the reprise are kept (they match commissions.leader_id).
    op.execute("DROP INDEX public.uq_commission_members_active_role")
    op.execute(
        "CREATE UNIQUE INDEX uq_commission_members_active_role ON public.commission_members "
        f"(commission_id, role) WHERE {ACTIVE_ROLE_FILTER}"
    )
    op.execute("ALTER TABLE public.commission_members DROP CONSTRAINT ck_commission_members_lead_seat")
    op.execute("ALTER TABLE public.commission_members DROP COLUMN lead_seat")
