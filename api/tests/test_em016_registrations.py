"""EM-016: list of the sessions and registration in one click, on the shared tables.

A full session refuses the registration with the message set in the EB, read in
bureau.v_parametres_em (key seances.message_seance_complete). Registrations close when
the session starts. No waiting list.

The test database has no schema bureau (it belongs to the EB): the fixture `parameters`
creates bureau.settings and bureau.v_parametres_em as the EB migration does
(supabase/migrations/202612302200_parametres_em.sql of Espace-Bureau), then drops them.
"""
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.cache import list_cache
from app.models.session import Session as SessionModel, SessionRegistration
from app.services.em_parameters import DEFAULTS
from app.services.session_service import SESSION_TIMEZONE
from tests.conftest import auth_headers, make_user, test_engine

EB_MESSAGE = "Séance pleine : message réglé dans l'EB pour le test."

PARAMETERS_SCHEMA = """
CREATE SCHEMA bureau;
CREATE TABLE bureau.settings (
  module text NOT NULL,
  key text NOT NULL,
  value jsonb NOT NULL,
  PRIMARY KEY (module, key)
);
CREATE VIEW bureau.v_parametres_em WITH (security_invoker = false) AS
SELECT s.module, s.key, s.value FROM bureau.settings s
WHERE (s.module, s.key) IN (('seances', 'message_seance_complete'), ('seances', 'message_scan_non_inscrit'));
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'em_api') THEN
    GRANT USAGE ON SCHEMA bureau TO em_api;
    GRANT SELECT ON bureau.v_parametres_em TO em_api;
  END IF;
END
$$;
"""


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


@pytest.fixture
def parameters(db):
    """bureau.settings and bureau.v_parametres_em, with the message set in the EB."""
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))
        connection.execute(text(PARAMETERS_SCHEMA))
        connection.execute(
            text("INSERT INTO bureau.settings VALUES ('seances', 'message_seance_complete', to_jsonb(CAST(:m AS text)))"),
            {"m": EB_MESSAGE},
        )
    yield
    db.close()
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))


def now_paris():
    return datetime.now(SESSION_TIMEZONE).replace(tzinfo=None)


def make_session(db, starts: datetime, seats=10, status="upcoming", theme="La liberté"):
    session = SessionModel(
        id=uuid.uuid4(),
        title="Séance de test",
        theme=theme,
        type="workshop",
        date=starts.date(),
        start_time=starts.time().replace(microsecond=0),
        end_time=(starts + timedelta(hours=2)).time().replace(microsecond=0),
        max_participants=seats,
        registered=0,
        status=status,
    )
    db.add(session)
    db.commit()
    return session


def fill(db, session, count, source="app"):
    for _ in range(count):
        db.add(SessionRegistration(session_id=session.id, user_id=make_user(db).id, source=source))
    session.registered = (session.registered or 0) + count
    db.commit()


def register(client, session, member):
    return client.post(f"/api/v1/sessions/{session.id}/register", headers=auth_headers(member))


def unregister(client, session, member):
    return client.delete(f"/api/v1/sessions/{session.id}/register", headers=auth_headers(member))


def detail(client, session, member):
    response = client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(member))
    assert response.status_code == 200, response.text
    return response.json()["data"]


def registrations(db, session):
    db.expire_all()
    return db.query(SessionRegistration).filter(SessionRegistration.session_id == session.id).count()


# ----------------------------------------------------------------------


def test_register_and_unregister_in_one_click(client, db):
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=3), seats=10)

    assert register(client, session, member).status_code == 200
    data = detail(client, session, member)
    assert data["isRegistered"] is True and data["registered"] == 1 and data["placesRemaining"] == 9
    assert data["registrationOpen"] is True and data["isFull"] is False and data["fullMessage"] is None

    assert unregister(client, session, member).status_code == 200
    data = detail(client, session, member)
    assert data["isRegistered"] is False and data["registered"] == 0 and data["placesRemaining"] == 10
    assert registrations(db, session) == 0


def test_list_shows_theme_date_registered_and_seats_left(client, db):
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=5), seats=4)
    fill(db, session, 3)

    response = client.get("/api/v1/sessions", headers=auth_headers(member))
    assert response.status_code == 200, response.text
    listed = {s["id"]: s for s in response.json()["data"]["data"]}
    entry = listed[str(session.id)]
    assert entry["theme"] == "La liberté" and entry["date"] == session.date.isoformat()
    assert (entry["registered"], entry["placesRemaining"], entry["isFull"]) == (3, 1, False)


def test_full_session_shows_the_eb_message_and_refuses(client, db, parameters):
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=2), seats=2)
    fill(db, session, 2)

    data = detail(client, session, member)
    assert data["isFull"] is True and data["placesRemaining"] == 0 and data["fullMessage"] == EB_MESSAGE

    response = register(client, session, member)
    assert response.status_code == 409
    assert response.json()["detail"] == EB_MESSAGE
    assert registrations(db, session) == 2  # no waiting list


def test_full_session_without_the_view_uses_the_eb_default(client, db):
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=2), seats=1)
    fill(db, session, 1)

    response = register(client, session, member)
    assert response.status_code == 409
    assert response.json()["detail"] == DEFAULTS[("seances", "message_seance_complete")]


def test_a_registration_made_on_site_takes_a_seat(client, db, parameters):
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=2), seats=2)
    fill(db, session, 1)
    fill(db, session, 1, source="on_site")
    assert register(client, session, member).status_code == 409


def test_started_session_refuses_registration_and_unregistration(client, db):
    member, registered = make_user(db), make_user(db)
    session = make_session(db, now_paris() - timedelta(minutes=30), seats=10)
    db.add(SessionRegistration(session_id=session.id, user_id=registered.id))
    session.registered = 1
    db.commit()

    assert detail(client, session, member)["registrationOpen"] is False
    response = register(client, session, member)
    assert response.status_code == 400 and "commencé" in response.json()["detail"]
    assert unregister(client, session, registered).status_code == 400
    assert registrations(db, session) == 1


@pytest.mark.parametrize("starts_in, status", [(timedelta(days=2), "cancelled"), (timedelta(days=-2), "upcoming")])
def test_cancelled_or_ended_session_refuses_registration(client, db, starts_in, status):
    """Cancelled in the EB, or over by its date (the stored status is never "completed")."""
    member = make_user(db)
    session = make_session(db, now_paris() + starts_in, status=status)
    assert register(client, session, member).status_code == 400


def test_second_registration_is_refused(client, db):
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=2))
    assert register(client, session, member).status_code == 200
    assert register(client, session, member).status_code == 400
    assert registrations(db, session) == 1


def test_guest_cannot_register_themself(client, db):
    guest = make_user(db, role="guest")
    session = make_session(db, now_paris() + timedelta(days=2))
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))  # invited, so still authenticated
    db.commit()
    other = make_session(db, now_paris() + timedelta(days=3))
    assert register(client, other, guest).status_code == 403


def test_registration_never_writes_the_sessions_table(client, db):
    """public.sessions belongs to the EB: the EM only writes session_registrations."""
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=2), seats=3)
    query = text("SELECT registered, updated_at FROM public.sessions WHERE id = :id")
    with test_engine.connect() as connection:
        before = connection.execute(query, {"id": session.id}).one()

    assert register(client, session, member).status_code == 200
    assert detail(client, session, member)["registered"] == 1  # counted on the registrations
    assert unregister(client, session, member).status_code == 200
    with test_engine.connect() as connection:
        assert connection.execute(query, {"id": session.id}).one() == before
