"""commissions: EB settings and archiving, two new capabilities (EB-010)

Revision ID: fb121851d5d4
Revises: 534af3be8470
Create Date: 2026-12-31 00:00:00.000000

The Espace Bureau manages the commissions (EB-010). The tables are in public, so
the migration is here. Documented in docs/schema-workspace/ (same PR).

public.commissions gains:
- applications_open (default true): the EB can close the applications. The EM does
  not read it yet (EM-015).
- whatsapp_url, drive_url, google_group_email: links of the commission. Not returned
  by the API of the EM (the WhatsApp link must not reach non-members; EM-015).
- archived_at, archived_by (users, ON DELETE SET NULL), archive_reason: who archived
  the commission and why. Checks: archived_by and archive_reason are empty while
  archived_at is empty; archive_reason is never an empty or blank string.
  Not tied to status by a constraint: the v1 admin of the EM still archives without
  a reason, and some commissions may already be archived.

public.commission_permissions:
- two capabilities: manage_session_plan (Activités: session plan and work groups)
  and manage_awards (management of the Awards, which replaces the old test on the
  name "vie asso…" in can_manage_awards).
- unique partial index: one active (not revoked) capability per commission.

Data: manage_awards is given to the active commission whose name contains
"vie asso", case and accents ignored ("Commission Vie Asso" in dev and prod), so its
members get the Awards. More than one match: the migration fails instead of choosing.
granted_by: the oldest active super_admin, otherwise the oldest active admin.

No change of RLS nor of rights: em_api has table-level rights (27ec4af28567), the new
columns come with them.
"""
import unicodedata
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "fb121851d5d4"
down_revision: Union[str, None] = "534af3be8470"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_CAPABILITIES = ("publish_session_resources", "publish_minutes")
NEW_CAPABILITIES = ("manage_session_plan", "manage_awards")
# Same order and text as app/models/commission.py.
CAPABILITIES = OLD_CAPABILITIES + NEW_CAPABILITIES

# Searched in the name of the active commissions, case and accents ignored.
AWARDS_COMMISSION_NAME = "vie asso"


def _folded(name: str) -> str:
    """Lower case, accents removed, spaces collapsed: « Commission Vié  Àsso » -> « commission vie asso »."""
    decomposed = unicodedata.normalize("NFKD", name or "")
    bare = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(bare.lower().split())


def _in_list(values) -> str:
    return "capability IN (" + ",".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    # ---- public.commissions ----------------------------------------------------
    op.add_column(
        "commissions",
        sa.Column("applications_open", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column("commissions", sa.Column("whatsapp_url", sa.Text(), nullable=True))
    op.add_column("commissions", sa.Column("drive_url", sa.Text(), nullable=True))
    op.add_column("commissions", sa.Column("google_group_email", sa.Text(), nullable=True))
    op.add_column("commissions", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("commissions", sa.Column("archived_by", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("commissions", sa.Column("archive_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_commissions_archived_by", "commissions", "users", ["archived_by"], ["id"], ondelete="SET NULL"
    )
    op.create_check_constraint(
        "ck_commissions_archive_fields",
        "commissions",
        "archived_at IS NOT NULL OR (archived_by IS NULL AND archive_reason IS NULL)",
    )
    op.create_check_constraint(
        "ck_commissions_archive_reason_not_blank",
        "commissions",
        "archive_reason IS NULL OR btrim(archive_reason) <> ''",
    )

    # ---- public.commission_permissions -----------------------------------------
    op.drop_constraint("ck_commission_permissions_capability", "commission_permissions", type_="check")
    op.create_check_constraint(
        "ck_commission_permissions_capability", "commission_permissions", _in_list(CAPABILITIES)
    )
    op.create_index(
        "uq_commission_permissions_active",
        "commission_permissions",
        ["commission_id", "capability"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    # ---- Data: manage_awards for the current « Vie asso » commission ------------
    bind = op.get_bind()
    active = bind.execute(
        sa.text("SELECT id, name FROM public.commissions WHERE status = 'active' ORDER BY name")
    ).all()
    matches = [row for row in active if AWARDS_COMMISSION_NAME in _folded(row.name)]
    if not matches:
        return
    if len(matches) > 1:
        names = ", ".join(f"« {row.name.strip()} »" for row in matches)
        raise RuntimeError(
            f"EB-010 : plusieurs commissions actives contiennent « vie asso » ({names}). "
            "La migration ne choisit pas laquelle reçoit manage_awards : renommer ou archiver "
            "les autres, puis relancer la migration."
        )
    commission_id = matches[0].id

    granted_by = bind.execute(
        sa.text(
            "SELECT id FROM public.users "
            "WHERE status = 'active' AND role IN ('super_admin', 'admin') "
            "ORDER BY CASE role WHEN 'super_admin' THEN 0 ELSE 1 END, created_at NULLS LAST, id "
            "LIMIT 1"
        )
    ).scalar()
    if granted_by is None:
        raise RuntimeError(
            "EB-010 : une commission « Vie asso » active doit recevoir la capacité manage_awards, "
            "mais aucun super_admin ni admin actif ne peut figurer dans granted_by. "
            "Activer un administrateur, puis relancer la migration."
        )
    bind.execute(
        sa.text(
            "INSERT INTO public.commission_permissions (commission_id, capability, granted_by) "
            "VALUES (:commission_id, 'manage_awards', :granted_by)"
        ),
        {"commission_id": commission_id, "granted_by": granted_by},
    )


def downgrade() -> None:
    bind = op.get_bind()
    used = bind.execute(
        sa.text(
            "SELECT capability, count(*) FROM public.commission_permissions "
            "WHERE capability IN :caps GROUP BY capability ORDER BY capability"
        ).bindparams(sa.bindparam("caps", expanding=True)),
        {"caps": list(NEW_CAPABILITIES)},
    ).all()
    if used:
        detail = ", ".join(f"{capability} : {count}" for capability, count in used)
        raise RuntimeError(
            "EB-010 : retour en arrière refusé, des lignes de commission_permissions utilisent "
            f"les capacités ajoutées ({detail}). Les supprimer d'abord, en connaissance de cause : "
            "manage_awards donne l'accès aux Awards."
        )

    op.drop_index("uq_commission_permissions_active", table_name="commission_permissions")
    op.drop_constraint("ck_commission_permissions_capability", "commission_permissions", type_="check")
    op.create_check_constraint(
        "ck_commission_permissions_capability", "commission_permissions", _in_list(OLD_CAPABILITIES)
    )

    op.drop_constraint("ck_commissions_archive_reason_not_blank", "commissions", type_="check")
    op.drop_constraint("ck_commissions_archive_fields", "commissions", type_="check")
    op.drop_constraint("fk_commissions_archived_by", "commissions", type_="foreignkey")
    for column in (
        "archive_reason", "archived_by", "archived_at",
        "google_group_email", "drive_url", "whatsapp_url", "applications_open",
    ):
        op.drop_column("commissions", column)
