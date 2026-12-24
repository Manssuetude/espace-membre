"""Production guard of alembic/env.py (COM-002).

No test here can reach a real database: production-looking URLs use the reserved
.invalid top-level domain, which never resolves.
"""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import OperationalError

from app.core.config import settings
from app.core.migration_guard import (
    PROD_PROJECT_REF,
    ProdMigrationRefused,
    check_migration_allowed,
    targets_production,
)

PROD_POOLER_URL = f"postgresql://postgres.{PROD_PROJECT_REF}:s3cr%40t@aws-0-eu-west-1.pooler.invalid:5432/postgres"
PROD_DIRECT_URL = f"postgresql://postgres:s3cr%40t@db.{PROD_PROJECT_REF}.supabase.invalid:5432/postgres"
DEV_URL = "postgresql://postgres.jntenxczjjdrvcbwpylh:pw@aws-1-eu-west-1.pooler.invalid:5432/postgres"
LOCAL_URL = "postgresql://postgres:postgres@localhost:5432/manssu_local"

ALEMBIC_DIR = Path(__file__).resolve().parent.parent / "alembic"


@pytest.mark.parametrize("url", [PROD_POOLER_URL, PROD_DIRECT_URL])
def test_production_is_recognised_by_user_or_host(url):
    assert targets_production(url)


@pytest.mark.parametrize("url", [DEV_URL, LOCAL_URL])
def test_dev_and_local_are_not_production(url):
    assert not targets_production(url)


@pytest.mark.parametrize("cmd", ["upgrade", "downgrade", "stamp", "ensure_version", None])
@pytest.mark.parametrize("url", [PROD_POOLER_URL, PROD_DIRECT_URL])
def test_write_commands_on_production_are_refused(cmd, url):
    with pytest.raises(ProdMigrationRefused, match="PRODUCTION"):
        check_migration_allowed(cmd, url, {})


@pytest.mark.parametrize("value", ["", "non", "yes", "1", "true"])
def test_only_oui_lifts_the_refusal(value):
    with pytest.raises(ProdMigrationRefused):
        check_migration_allowed("upgrade", PROD_POOLER_URL, {"ALLOW_PROD_MIGRATION": value})


@pytest.mark.parametrize("value", ["oui", "OUI", " oui "])
def test_override_allows_writing_to_production(value):
    check_migration_allowed("upgrade", PROD_POOLER_URL, {"ALLOW_PROD_MIGRATION": value})


@pytest.mark.parametrize("cmd", ["current", "check", "revision", "history", "heads"])
def test_read_only_commands_are_allowed_on_production(cmd):
    check_migration_allowed(cmd, PROD_POOLER_URL, {})


@pytest.mark.parametrize("cmd", ["upgrade", "downgrade", "stamp", None])
@pytest.mark.parametrize("url", [DEV_URL, LOCAL_URL])
def test_write_commands_on_dev_and_local_are_allowed(cmd, url):
    check_migration_allowed(cmd, url, {})


def test_refusal_message_does_not_leak_the_connection_url():
    with pytest.raises(ProdMigrationRefused) as excinfo:
        check_migration_allowed("upgrade", PROD_POOLER_URL, {})
    message = str(excinfo.value)
    assert "s3cr" not in message
    assert PROD_PROJECT_REF not in message
    assert "ALLOW_PROD_MIGRATION=oui" in message


# --- Through the real alembic/env.py -------------------------------------------------


@pytest.fixture
def settings_on_production(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "DB_USER", f"postgres.{PROD_PROJECT_REF}")
    monkeypatch.setattr(settings, "DB_PASSWORD", "s3cr@t")
    monkeypatch.setattr(settings, "SUPABASE_HOST", "aws-0-eu-west-1.pooler.invalid")
    monkeypatch.delenv("ALLOW_PROD_MIGRATION", raising=False)


def alembic_config():
    # No ini file: env.py then skips fileConfig, which would reconfigure the test logging.
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    return config


@pytest.mark.parametrize("run", [
    lambda cfg: command.upgrade(cfg, "head"),
    lambda cfg: command.downgrade(cfg, "-1"),
    lambda cfg: command.stamp(cfg, "head"),
], ids=["upgrade", "downgrade", "stamp"])
def test_env_py_refuses_production_before_connecting(settings_on_production, run):
    with pytest.raises(ProdMigrationRefused):
        run(alembic_config())


def test_env_py_lets_the_override_through(settings_on_production, monkeypatch):
    monkeypatch.setenv("ALLOW_PROD_MIGRATION", "oui")
    # The guard lets it pass; the connection then fails on the .invalid host.
    with pytest.raises(OperationalError):
        command.upgrade(alembic_config(), "head")
