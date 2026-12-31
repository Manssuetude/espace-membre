"""EM-065: the rights of em_api follow qui_ecrit_quoi.csv, and the guards hold.

No database needed: the migration's lists are compared with the shared table and
with the models. The rights in a real database are checked by
tests/sql/role_em_api_test.sql (CI, after the migrations).
"""
import csv
import importlib.util
from pathlib import Path

import pytest

import app.models  # noqa: F401  (registers every model)
import app.models.questionnaire  # noqa: F401
from app.core.connection_guard import DatabaseUrlRefused, check_database_url
from app.core.migration_guard import ApiRoleMigrationRefused, check_migration_role
from app.database import Base

API_DIR = Path(__file__).resolve().parents[1]
CSV_PATH = API_DIR.parent / "docs" / "schema-workspace" / "qui_ecrit_quoi.csv"
MIGRATION_PATH = API_DIR / "alembic" / "versions" / "27ec4af28567_role_em_api.py"
# Migrations after 27ec4af28567 that create a table of public and grant em_api its rights.
LATER_MIGRATION_PATHS = [API_DIR / "alembic" / "versions" / "534af3be8470_member_sessions.py"]

DEV_REF = "jntenxczjjdrvcbwpylh"
PROD_REF = "rbfjefhqlmujqxcogufu"


def load_migration(path=MIGRATION_PATH):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def csv_public():
    """{object name: (written by EM, read by EM)} for the schema public."""
    rows = {}
    with open(CSV_PATH, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["Schéma"] == "public":
                name = row["Table ou vue"].removesuffix(" (vue)")
                rows[name] = ("EM" in row["Écrite par"], "EM" in row["Lue par"])
    return rows


migration = load_migration()
LATER = [load_migration(path) for path in LATER_MIGRATION_PATHS]
# Every right em_api gets on public: 27ec4af28567, then the tables created since.
EM_WRITE = set(migration.V2_WRITE).union(*(m.EM_WRITE for m in LATER))
EM_DELETE = set(migration.V2_DELETE).union(*(m.EM_DELETE for m in LATER))
CSV = csv_public()
# Tables the EM writes only in part, with a right that is not in V2_WRITE: they stay in V2_READ.
# session_invites: the EB creates and cancels the invitations, the guest registration of the EM
# marks one as used (UPDATE kept by b3d5f7a9c1e2, « EB (création, annulation), EM (lien utilisé) »).
PARTIAL_EM_WRITE = {"session_invites"}


def test_v2_write_is_what_the_em_writes_in_the_table():
    expected = {name for name, (written, _) in CSV.items() if written} - {"alembic_version"} - PARTIAL_EM_WRITE
    assert EM_WRITE == expected


def test_v2_read_is_what_the_em_only_reads():
    expected = {name for name, (written, read) in CSV.items() if read and (not written or name in PARTIAL_EM_WRITE)}
    expected |= {"alembic_version"}
    assert set(migration.V2_READ) == expected


def test_every_table_of_the_models_is_covered_except_guest_decisions():
    tables = {table.name for table in Base.metadata.sorted_tables}
    covered = EM_WRITE | set(migration.V2_READ)
    assert tables - covered == {"guest_decisions"}
    assert set(migration.V2_READ) - tables == {
        "alembic_version", "active_members", "member_current_consents", "directory_members", "guest_invitation_counts",
    }


def test_v1_admin_blocks_only_widen_tables_the_role_already_sees():
    assert set(migration.V1_ADMIN_WRITE) <= set(migration.V2_READ)
    assert not set(migration.V1_ADMIN_WRITE) & set(migration.V2_WRITE)
    assert set(migration.V1_ADMIN_DELETE) <= set(migration.V2_WRITE) | set(migration.V1_ADMIN_WRITE)
    assert set(migration.V2_DELETE) <= set(migration.V2_WRITE)
    assert "otps" in migration.V2_DELETE


def test_member_sessions_rights_em008():
    """EM-008: the EM writes member_sessions; DELETE only for the cron purge."""
    sessions = LATER[0]
    assert sessions.EM_WRITE == ("member_sessions",) and sessions.EM_DELETE == ("member_sessions",)
    assert sessions.down_revision == migration.revision
    assert EM_DELETE <= EM_WRITE | set(migration.V1_ADMIN_WRITE) | set(migration.V1_ADMIN_DELETE)


def test_no_list_names_a_view_or_the_eb_schemas():
    every_name = (migration.V2_WRITE + migration.V2_DELETE + migration.V1_ADMIN_WRITE + migration.V1_ADMIN_DELETE)
    assert not any("." in name for name in every_name + migration.V2_READ)
    assert not {"active_members", "member_current_consents", "directory_members", "guest_invitation_counts"} & set(every_name)


# ---------------------------------------------------------------- startup guard


@pytest.mark.parametrize("user", ["postgres", f"postgres.{DEV_REF}", "POSTGRES"])
def test_development_refuses_postgres(user):
    with pytest.raises(DatabaseUrlRefused, match="postgres"):
        check_database_url("development", f"postgresql://{user}:pw@pooler.example.com:6543/postgres")


@pytest.mark.parametrize("user", ["eb_api", f"eb_api.{DEV_REF}", "anon", "em_api_old", "authenticator"])
def test_development_refuses_any_role_but_em_api(user):
    with pytest.raises(DatabaseUrlRefused, match="em_api"):
        check_database_url("development", f"postgresql://{user}:pw@pooler.example.com:6543/postgres")


def test_refusal_of_eb_api_never_contains_the_url():
    with pytest.raises(DatabaseUrlRefused) as error:
        check_database_url("development", f"postgresql://eb_api.{DEV_REF}:SECRETPW@pooler.example.com:6543/postgres")
    assert "SECRETPW" not in str(error.value) and "pooler.example.com" not in str(error.value)


@pytest.mark.parametrize("user", ["em_api", f"em_api.{DEV_REF}", "EM_API"])
def test_development_accepts_em_api(user):
    check_database_url("development", f"postgresql://{user}:pw@pooler.example.com:6543/postgres")


def test_development_refuses_the_production_project():
    with pytest.raises(DatabaseUrlRefused, match="production"):
        check_database_url("development", f"postgresql://em_api.{PROD_REF}:pw@pooler.example.com:6543/postgres")


def test_development_accepts_em_api_on_dev():
    check_database_url("development", f"postgresql://em_api.{DEV_REF}:pw@pooler.example.com:6543/postgres")


def test_production_still_accepts_postgres_while_the_v1_runs():
    check_database_url("production", f"postgresql://postgres.{PROD_REF}:pw@pooler.example.com:5432/postgres")


def test_no_database_url_means_no_check():
    check_database_url("development", "")


def test_refusal_never_contains_the_url():
    with pytest.raises(DatabaseUrlRefused) as error:
        check_database_url("development", "postgresql://postgres:SECRETPW@pooler.example.com:6543/postgres")
    assert "SECRETPW" not in str(error.value)


def test_settings_use_database_url_when_set(monkeypatch):
    from app.core.config import Settings

    url = f"postgresql://em_api.{DEV_REF}:pw@pooler.example.com:6543/postgres"
    monkeypatch.setenv("DATABASE_URL", url)
    assert Settings(_env_file=None, ENVIRONMENT="development").DATABASE_URL == url

    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:SECRETPW@pooler.example.com:6543/postgres")
    with pytest.raises(ValueError) as error:
        Settings(_env_file=None, ENVIRONMENT="development")
    assert "SECRETPW" not in str(error.value)


def test_settings_keep_the_local_database_without_database_url(monkeypatch):
    from app.core.config import Settings

    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None, ENVIRONMENT="development", LOCAL_DB_USER="postgres", LOCAL_DB_NAME="manssu_local")
    assert settings.DATABASE_URL.startswith("postgresql://postgres:")


# ---------------------------------------------------------------- migrations


@pytest.mark.parametrize("command", ["upgrade", "downgrade", "stamp", None])
def test_migrations_refuse_em_api(command):
    with pytest.raises(ApiRoleMigrationRefused, match="postgres"):
        check_migration_role(command, f"postgresql://em_api.{DEV_REF}:pw@pooler.example.com:5432/postgres")


@pytest.mark.parametrize("command", ["current", "check", "history"])
def test_read_only_commands_are_allowed_with_em_api(command):
    check_migration_role(command, f"postgresql://em_api.{DEV_REF}:pw@pooler.example.com:5432/postgres")


def test_migrations_run_as_postgres():
    check_migration_role("upgrade", f"postgresql://postgres.{DEV_REF}:pw@pooler.example.com:5432/postgres")


def test_the_partial_writes_are_marked_in_the_table():
    """A partial write of the EM is named in « Écrite par » (qui_ecrit_quoi.csv)."""
    with open(CSV_PATH, newline="", encoding="utf-8") as handle:
        rows = {row["Table ou vue"]: row["Écrite par"] for row in csv.DictReader(handle) if row["Schéma"] == "public"}
    assert rows["session_invites"] == "EB (création, annulation), EM (lien utilisé)"
