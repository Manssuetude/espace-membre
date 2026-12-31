"""EB-116: two leaders per commission (commission_members.lead_seat, migration 4c6e8a0b2d14).

The constraints are checked on the test database (create_all builds the same index and CHECK
from the model); the reprise of commissions.leader_id is run for real with Alembic on
throwaway databases next to TEST_DATABASE_URL (names ending in _eb116_*), never on dev or prod.
"""
import os
import uuid
from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.core.cache import list_cache
from app.core.config import settings
from app.models.commission import Commission, CommissionMember
from tests.conftest import auth_headers, make_user


@pytest.fixture(autouse=True)
def _clear_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def make_commission(db, name=None, leader_id=None):
    commission = Commission(
        id=uuid.uuid4(), name=name or f"Commission {uuid.uuid4().hex[:6]}", status="active",
        leader_id=leader_id, created_at=datetime.utcnow(), updated_at=datetime.utcnow(),
    )
    db.add(commission)
    db.commit()
    return commission


def add_row(db, commission, user, role="member", seat=None):
    row = CommissionMember(
        id=uuid.uuid4(), commission_id=commission.id, user_id=user.id,
        joined_at=datetime.utcnow(), role=role, lead_seat=seat,
    )
    db.add(row)
    db.commit()
    return row


def refused(db, commission, role, seat=None):
    with pytest.raises(IntegrityError):
        add_row(db, commission, make_user(db), role, seat)
    db.rollback()


# ---------------------------------------------------------------- constraints


def test_deux_responsables_et_un_vice_acceptes(db):
    commission = make_commission(db)
    add_row(db, commission, make_user(db), "leader", 1)
    add_row(db, commission, make_user(db), "leader", 2)
    add_row(db, commission, make_user(db), "vice")
    add_row(db, commission, make_user(db))
    assert len(commission.leaders) == 2


def test_un_troisieme_responsable_est_refuse(db):
    commission = make_commission(db)
    add_row(db, commission, make_user(db), "leader", 1)
    add_row(db, commission, make_user(db), "leader", 2)
    refused(db, commission, "leader", 1)
    refused(db, commission, "leader", 2)
    refused(db, commission, "leader")  # an empty seat counts as seat 1


def test_un_deuxieme_vice_est_refuse(db):
    commission = make_commission(db)
    add_row(db, commission, make_user(db), "vice")
    refused(db, commission, "vice")


def test_la_place_n_existe_que_pour_un_responsable(db):
    commission = make_commission(db)
    refused(db, commission, "leader", 3)
    refused(db, commission, "vice", 1)
    refused(db, commission, "member", 2)


def test_un_ancien_responsable_libere_sa_place(db):
    commission = make_commission(db)
    former = add_row(db, commission, make_user(db), "leader", 1)
    former.left_at = datetime.utcnow()
    db.commit()
    add_row(db, commission, make_user(db), "leader", 1)
    add_row(db, commission, make_user(db), "leader", 2)


# ---------------------------------------------------------------- API


def test_les_deux_responsables_sont_affiches_et_le_sont(client, db):
    first, second, member = make_user(db), make_user(db), make_user(db)
    # leader_id points at someone else: the EM does not read it any more.
    commission = make_commission(db, leader_id=member.id)
    add_row(db, commission, second, "leader", 2)
    add_row(db, commission, first, "leader", 1)
    add_row(db, commission, member)

    detail = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(second)).json()["data"]
    assert [leader["id"] for leader in detail["leaders"]] == [str(first.id), str(second.id)]
    assert detail["is_leader"] is True and "leader" not in detail
    seen_by_member = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(member)).json()["data"]
    assert seen_by_member["is_leader"] is False

    listed = client.get("/api/v1/commissions", params={"limit": 100}, headers=auth_headers(member)).json()["data"]
    (summary,) = [c for c in listed["data"] if c["id"] == str(commission.id)]
    assert [leader["id"] for leader in summary["leaders"]] == [str(first.id), str(second.id)]

    mine = client.get("/api/v1/commissions/me", headers=auth_headers(second)).json()["data"]
    assert [c.get("is_leader", c.get("isLeader")) for c in mine if c["id"] == str(commission.id)] == [True]


def test_la_nouvelle_candidature_est_envoyee_aux_deux_responsables(client, db, resend):
    first, second, applicant = make_user(db), make_user(db), make_user(db)
    commission = make_commission(db)
    add_row(db, commission, first, "leader", 1)
    add_row(db, commission, second, "leader", 2)
    response = client.post(
        f"/api/v1/commissions/{commission.id}/apply",
        json={"reason": "Je souhaite rejoindre la commission."},
        headers=auth_headers(applicant),
    )
    assert response.status_code == 200, response.text
    recipients = set()
    for call in resend.calls:
        messages = call["json"] if isinstance(call["json"], list) else [call["json"]]
        for message in messages:
            if "Nouvelle candidature" in message.get("subject", ""):
                to = message["to"]
                recipients.update(to if isinstance(to, list) else [to])
    sent_to = " ".join(recipients)
    assert first.email in sent_to and second.email in sent_to
    assert applicant.email not in sent_to


# ---------------------------------------------------------------- migration and reprise

PREVIOUS = "9e1f3a5c7b20"
REVISION = "4c6e8a0b2d14"
ALEMBIC_DIR = Path(__file__).resolve().parents[1] / "alembic"
SERVER_URL = make_url(os.environ.get("TEST_DATABASE_URL", "postgresql://localhost/manssu_test"))
TEMPLATE = f"{SERVER_URL.database}_eb116_template"


def _admin_engine():
    return create_engine(SERVER_URL, isolation_level="AUTOCOMMIT")


def _url(database):
    return SERVER_URL.set(database=database).render_as_string(hide_password=False)


def _alembic(monkeypatch, database):
    monkeypatch.setattr(settings, "EXPLICIT_DATABASE_URL", _url(database))
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    return config


def _drop(connection, database):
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
    name = f"{SERVER_URL.database}_eb116_{uuid.uuid4().hex[:8]}"
    engine = _admin_engine()
    with engine.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}" TEMPLATE "{template}"'))
    db_engine = create_engine(_url(name))
    yield name, db_engine
    db_engine.dispose()
    with engine.connect() as connection:
        _drop(connection, name)
    engine.dispose()


def _user(conn):
    user_id = uuid.uuid4()
    conn.execute(
        text("INSERT INTO public.users (id, email, first_name, last_name, role, status, created_at) "
             "VALUES (:id, :email, 'Toto', 'Durand', 'member', 'active', now())"),
        {"id": user_id, "email": f"{user_id.hex[:10]}@example.com"},
    )
    return user_id


def _commission(conn, leader_id=None):
    commission_id = uuid.uuid4()
    conn.execute(
        text("INSERT INTO public.commissions (id, name, status, leader_id, created_at, updated_at) "
             "VALUES (:id, :name, 'active', :leader, now(), now())"),
        {"id": commission_id, "name": f"Commission {commission_id.hex[:6]}", "leader": leader_id},
    )
    return commission_id


def _row(conn, commission_id, user_id, role="member"):
    conn.execute(
        text("INSERT INTO public.commission_members (id, commission_id, user_id, joined_at, role) "
             "VALUES (gen_random_uuid(), :c, :u, '2025-01-01', :r)"),
        {"c": commission_id, "u": user_id, "r": role},
    )


def _active(conn, commission_id):
    return conn.execute(
        text("SELECT user_id, role, lead_seat FROM public.commission_members "
             "WHERE commission_id = :c AND left_at IS NULL ORDER BY role, lead_seat NULLS FIRST"),
        {"c": commission_id},
    ).all()


def test_reprise_de_leader_id(monkeypatch, database):
    name, engine = database
    with engine.begin() as conn:
        alone, member, vice, already, other, nobody_leader = (_user(conn) for _ in range(6))
        without_row = _commission(conn, alone)
        as_member = _commission(conn, member)
        _row(conn, as_member, member)
        as_vice = _commission(conn, vice)
        _row(conn, as_vice, vice, "vice")
        done = _commission(conn, already)
        _row(conn, done, already, "leader")
        seat_taken = _commission(conn, alone)
        _row(conn, seat_taken, other, "leader")
        empty = _commission(conn)
        _row(conn, empty, nobody_leader)

    command.upgrade(_alembic(monkeypatch, name), REVISION)

    with engine.connect() as conn:
        assert _active(conn, without_row) == [(alone, "leader", 1)]
        assert _active(conn, as_member) == [(member, "leader", 1)]
        assert _active(conn, as_vice) == [(vice, "leader", 1)]
        assert _active(conn, done) == [(already, "leader", None)]  # untouched
        assert _active(conn, seat_taken) == [(other, "leader", None), (alone, "leader", 2)]
        assert _active(conn, empty) == [(nobody_leader, "member", None)]
        # The member's and the vice's rows are closed, not deleted (history).
        closed = conn.execute(
            text("SELECT count(*) FROM public.commission_members WHERE left_at IS NOT NULL")
        ).scalar()
        assert closed == 2
        # leader_id is kept.
        assert conn.execute(
            text("SELECT leader_id FROM public.commissions WHERE id = :c"), {"c": as_member}
        ).scalar() == member
