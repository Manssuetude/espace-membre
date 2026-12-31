"""Migration 8d2f4b6a1e93 (award_categories.edition_year), run for real with Alembic on a
throwaway database next to TEST_DATABASE_URL, never on dev or prod (same method as
tests/test_eb010_migration.py)."""
import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from tests.test_eb010_migration import SERVER_URL, _admin_engine, _alembic, _drop, _url

PREVIOUS = "3c7e1a9d2b40"
REVISION = "8d2f4b6a1e93"


@pytest.fixture
def database(monkeypatch):
    name = f"{SERVER_URL.database}_awards_{uuid.uuid4().hex[:8]}"
    admin = _admin_engine()
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    config = _alembic(monkeypatch, name)
    command.upgrade(config, PREVIOUS)
    engine = create_engine(_url(name))
    yield config, engine
    engine.dispose()
    with admin.connect() as connection:
        _drop(connection, name)
    admin.dispose()


def add_category(conn, **extra):
    columns = {"id": uuid.uuid4(), "name": "Prix existant", "target_type": "member", "nominations_open": False,
               "created_at": "2026-06-01", "updated_at": "2026-06-01", **extra}
    names = ", ".join(columns)
    values = ", ".join(f":{key}" for key in columns)
    conn.execute(text(f"INSERT INTO public.award_categories ({names}) VALUES ({values})"), columns)
    return columns["id"]


def test_existing_prizes_go_to_2026_with_an_index(database):
    config, engine = database
    with engine.begin() as conn:
        first, second = add_category(conn), add_category(conn, name="Autre prix")
    command.upgrade(config, REVISION)
    with engine.connect() as conn:
        years = dict(conn.execute(text("SELECT id, edition_year FROM public.award_categories")).all())
    # Every existing prize (ours, and those an earlier migration inserts) is of 2026.
    assert {first, second} <= set(years)
    assert set(years.values()) == {2026}
    columns = {c["name"]: c for c in inspect(engine).get_columns("award_categories")}
    assert columns["edition_year"]["nullable"] is False
    indexes = {i["name"]: i["column_names"] for i in inspect(engine).get_indexes("award_categories")}
    assert indexes["ix_award_categories_edition_year"] == ["edition_year"]


def test_a_prize_without_a_year_is_refused(database):
    config, engine = database
    command.upgrade(config, REVISION)
    with pytest.raises(IntegrityError), engine.begin() as conn:
        add_category(conn)


def test_downgrade_then_upgrade(database):
    config, engine = database
    with engine.begin() as conn:
        add_category(conn)
    command.upgrade(config, REVISION)
    command.downgrade(config, PREVIOUS)
    assert "edition_year" not in {c["name"] for c in inspect(engine).get_columns("award_categories")}
    command.upgrade(config, REVISION)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT edition_year FROM public.award_categories")).scalar() == 2026
