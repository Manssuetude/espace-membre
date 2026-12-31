"""EB-010 migration fb121851d5d4, run for real with Alembic on throwaway databases.

The databases are created next to TEST_DATABASE_URL (same server, local or the CI job),
never on dev or prod: a template migrated to the revision before (534af3be8470), then one
copy per test. Their names end in _eb010_*; they are dropped at the end.
"""
import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.core.config import settings

PREVIOUS = "534af3be8470"
REVISION = "fb121851d5d4"
ALEMBIC_DIR = Path(__file__).resolve().parents[1] / "alembic"
SERVER_URL = make_url(os.environ.get("TEST_DATABASE_URL", "postgresql://localhost/manssu_test"))
TEMPLATE = f"{SERVER_URL.database}_eb010_template"


def _admin_engine():
    return create_engine(SERVER_URL, isolation_level="AUTOCOMMIT")


def _url(database: str) -> str:
    return SERVER_URL.set(database=database).render_as_string(hide_password=False)


def _alembic(monkeypatch, database: str) -> Config:
    """An Alembic config on `database`, without alembic.ini (its logging setup would
    silence the app loggers for the other tests)."""
    monkeypatch.setattr(settings, "EXPLICIT_DATABASE_URL", _url(database))
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    return config


def _drop(connection, database: str) -> None:
    connection.execute(text(f'DROP DATABASE IF EXISTS "{database}" WITH (FORCE)'))


@pytest.fixture(scope="module")
def template():
    engine = _admin_engine()
    with engine.connect() as connection:
        _drop(connection, TEMPLATE)
        connection.execute(text(f'CREATE DATABASE "{TEMPLATE}"'))
    mp = pytest.MonkeyPatch()
    try:
        command.upgrade(_alembic(mp, TEMPLATE), PREVIOUS)
    finally:
        mp.undo()
    yield TEMPLATE
    with engine.connect() as connection:
        _drop(connection, TEMPLATE)
    engine.dispose()


@pytest.fixture
def database(template):
    """A fresh copy of the template, at revision 534af3be8470."""
    name = f"{SERVER_URL.database}_eb010_{uuid.uuid4().hex[:8]}"
    engine = _admin_engine()
    with engine.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}" TEMPLATE "{template}"'))
    db_engine = create_engine(_url(name))
    yield name, db_engine
    db_engine.dispose()
    with engine.connect() as connection:
        _drop(connection, name)
    engine.dispose()


def add_user(conn, role="member", status="active", created_at="2025-01-01"):
    user_id = uuid.uuid4()
    conn.execute(
        text(
            "INSERT INTO public.users (id, email, first_name, last_name, role, status, created_at) "
            "VALUES (:id, :email, 'Toto', 'Durand', :role, :status, :created_at)"
        ),
        {"id": user_id, "email": f"{user_id.hex[:10]}@example.com", "role": role, "status": status,
         "created_at": created_at},
    )
    return user_id


def add_commission(conn, name, status="active"):
    commission_id = uuid.uuid4()
    conn.execute(
        text(
            "INSERT INTO public.commissions (id, name, status, created_at, updated_at) "
            "VALUES (:id, :name, :status, now(), now())"
        ),
        {"id": commission_id, "name": name, "status": status},
    )
    return commission_id


def permissions(conn):
    return conn.execute(
        text("SELECT commission_id, capability, granted_by FROM public.commission_permissions ORDER BY created_at")
    ).all()


def test_upgrade_on_an_empty_database_adds_nothing(monkeypatch, database):
    name, engine = database
    command.upgrade(_alembic(monkeypatch, name), REVISION)
    with engine.connect() as conn:
        assert permissions(conn) == []
        columns = set(
            conn.execute(
                text("SELECT column_name FROM information_schema.columns "
                     "WHERE table_schema = 'public' AND table_name = 'commissions'")
            ).scalars()
        )
        assert {"applications_open", "whatsapp_url", "drive_url", "google_group_email",
                "archived_at", "archived_by", "archive_reason"} <= columns
        assert "can_publish" not in columns


def test_upgrade_gives_manage_awards_to_commission_vie_asso(monkeypatch, database):
    name, engine = database
    with engine.begin() as conn:
        add_user(conn, role="admin", created_at="2024-01-01")  # older, but only an admin
        add_user(conn, role="super_admin", status="suspended", created_at="2023-01-01")
        oldest_super_admin = add_user(conn, role="super_admin", created_at="2025-01-01")
        add_user(conn, role="super_admin", created_at="2026-01-01")
        vie_asso = add_commission(conn, "Commission Vie Asso")  # exact name in dev and prod
        add_commission(conn, "Commission Vie Asso 2024", status="archived")  # archived: ignored
        add_commission(conn, "Commission Communication Digitale ")
        add_commission(conn, "Commission Activités ")

    command.upgrade(_alembic(monkeypatch, name), REVISION)

    with engine.connect() as conn:
        rows = permissions(conn)
    assert [(r.commission_id, r.capability, r.granted_by) for r in rows] == [
        (vie_asso, "manage_awards", oldest_super_admin)
    ]


@pytest.mark.parametrize(
    "commission_name",
    ["Commission Vie Asso", "COMMISSION VIE ASSO ", "Vie associative", "Commission Vié Àsso"],
)
def test_upgrade_ignores_case_and_accents(monkeypatch, database, commission_name):
    name, engine = database
    with engine.begin() as conn:
        add_user(conn, role="super_admin")
        commission = add_commission(conn, commission_name)
        add_commission(conn, "Commission Restitution ")

    command.upgrade(_alembic(monkeypatch, name), REVISION)
    with engine.connect() as conn:
        assert [r.commission_id for r in permissions(conn)] == [commission]


def test_upgrade_fails_when_two_commissions_match(monkeypatch, database):
    name, engine = database
    with engine.begin() as conn:
        add_user(conn, role="super_admin")
        add_commission(conn, "Commission Vie Asso")
        add_commission(conn, "Vie associative et festivités")

    with pytest.raises(RuntimeError, match="plusieurs commissions actives contiennent « vie asso »"):
        command.upgrade(_alembic(monkeypatch, name), REVISION)
    with engine.connect() as conn:  # nothing applied (transactional DDL)
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == PREVIOUS


def test_upgrade_falls_back_on_the_oldest_admin(monkeypatch, database):
    name, engine = database
    with engine.begin() as conn:
        add_user(conn, role="admin", created_at="2026-01-01")
        oldest_admin = add_user(conn, role="admin", created_at="2025-01-01")
        add_user(conn, role="super_admin", status="suspended")
        add_commission(conn, "Commission Vie Asso")

    command.upgrade(_alembic(monkeypatch, name), REVISION)
    with engine.connect() as conn:
        assert [r.granted_by for r in permissions(conn)] == [oldest_admin]


def test_upgrade_fails_clearly_without_any_admin(monkeypatch, database):
    name, engine = database
    with engine.begin() as conn:
        add_user(conn, role="member")
        add_commission(conn, "Commission Vie Asso")

    with pytest.raises(RuntimeError, match="aucun super_admin ni admin actif"):
        command.upgrade(_alembic(monkeypatch, name), REVISION)
    with engine.connect() as conn:  # nothing applied (transactional DDL)
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == PREVIOUS


def test_downgrade_then_upgrade(monkeypatch, database):
    name, engine = database
    config = _alembic(monkeypatch, name)
    command.upgrade(config, REVISION)
    command.downgrade(config, PREVIOUS)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == PREVIOUS
        columns = set(
            conn.execute(
                text("SELECT column_name FROM information_schema.columns "
                     "WHERE table_schema = 'public' AND table_name = 'commissions'")
            ).scalars()
        )
        assert "archived_at" not in columns and "applications_open" not in columns
        definition = conn.execute(
            text("SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                 "WHERE conname = 'ck_commission_permissions_capability'")
        ).scalar()
        assert "manage_awards" not in definition and "publish_minutes" in definition
    command.upgrade(config, REVISION)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == REVISION


def test_downgrade_refused_while_new_capabilities_are_used(monkeypatch, database):
    name, engine = database
    with engine.begin() as conn:
        add_user(conn, role="super_admin")
        add_commission(conn, "Commission Vie Asso")
    config = _alembic(monkeypatch, name)
    command.upgrade(config, REVISION)

    with pytest.raises(RuntimeError, match="manage_awards : 1"):
        command.downgrade(config, PREVIOUS)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == REVISION


@pytest.fixture
def migrated(monkeypatch, database):
    name, engine = database
    command.upgrade(_alembic(monkeypatch, name), REVISION)
    with engine.begin() as conn:
        admin = add_user(conn, role="admin")
        commission = add_commission(conn, "Communication")
    return engine, admin, commission


def _fails(engine, sql, params):
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(text(sql), params)


def test_archive_constraints(migrated):
    engine, admin, commission = migrated
    update = "UPDATE public.commissions SET archived_at = :at, archived_by = :by, archive_reason = :reason WHERE id = :id"
    base = {"id": commission, "at": None, "by": None, "reason": None}
    _fails(engine, update, {**base, "by": admin})              # archived_by without archived_at
    _fails(engine, update, {**base, "reason": "Fin"})          # reason without archived_at
    _fails(engine, update, {**base, "at": "2026-12-31", "reason": ""})    # empty reason
    _fails(engine, update, {**base, "at": "2026-12-31", "reason": "   "})  # blank reason
    with engine.begin() as conn:
        conn.execute(text(update), {**base, "at": "2026-12-31", "by": admin, "reason": "Fin du projet"})
        conn.execute(text(update), {**base, "at": "2026-12-31"})  # v1 admin: archived, no reason
        conn.execute(
            text("UPDATE public.commissions SET status = 'archived', archived_at = NULL WHERE id = :id"),
            {"id": commission},
        )  # not tied to status
        assert conn.execute(
            text("SELECT applications_open FROM public.commissions WHERE id = :id"), {"id": commission}
        ).scalar() is True
    with engine.begin() as conn:  # archived_by: ON DELETE SET NULL
        conn.execute(text(update), {**base, "at": "2026-12-31", "by": admin, "reason": "Fin"})
        conn.execute(text("DELETE FROM public.users WHERE id = :id"), {"id": admin})
        assert conn.execute(
            text("SELECT archived_by FROM public.commissions WHERE id = :id"), {"id": commission}
        ).scalar() is None


def test_capability_values_and_unique_active_index(migrated):
    engine, admin, commission = migrated
    insert = (
        "INSERT INTO public.commission_permissions (commission_id, capability, granted_by, revoked_at) "
        "VALUES (:c, :cap, :by, :revoked)"
    )
    with engine.begin() as conn:
        for capability in ("publish_session_resources", "publish_minutes", "manage_session_plan", "manage_awards"):
            conn.execute(text(insert), {"c": commission, "cap": capability, "by": admin, "revoked": None})
        # a revoked row may sit next to the active one
        conn.execute(text(insert), {"c": commission, "cap": "manage_awards", "by": admin, "revoked": "2026-12-01"})
    _fails(engine, insert, {"c": commission, "cap": "can_publish", "by": admin, "revoked": None})
    _fails(engine, insert, {"c": commission, "cap": "manage_awards", "by": admin, "revoked": None})
    with engine.connect() as conn:
        definition = conn.execute(
            text("SELECT indexdef FROM pg_indexes WHERE indexname = 'uq_commission_permissions_active'")
        ).scalar()
    assert "UNIQUE" in definition and "(commission_id, capability)" in definition
    assert "revoked_at IS NULL" in definition


def test_rls_and_rights_of_em_api_unchanged(migrated):
    engine, _, _ = migrated
    with engine.connect() as conn:
        rls = dict(
            conn.execute(
                text("SELECT relname, relrowsecurity FROM pg_class "
                     "WHERE relname IN ('commissions', 'commission_permissions') AND relkind = 'r'")
            ).all()
        )
        rights = conn.execute(
            text("SELECT table_name, string_agg(privilege_type, ',' ORDER BY privilege_type) "
                 "FROM information_schema.role_table_grants "
                 "WHERE grantee = 'em_api' AND table_name IN ('commissions', 'commission_permissions') "
                 "GROUP BY table_name")
        ).all()
        column_grants = conn.execute(
            text("SELECT count(*) FROM information_schema.column_privileges "
                 "WHERE grantee = 'em_api' AND table_name = 'commissions' AND column_name = 'whatsapp_url'")
        ).scalar()
    assert rls == {"commissions": True, "commission_permissions": True}
    assert dict(rights) == {
        "commissions": "DELETE,INSERT,SELECT,UPDATE",  # v1 admin, until EM-026
        "commission_permissions": "SELECT",
    }
    assert column_grants > 0  # table-level rights cover the new columns
