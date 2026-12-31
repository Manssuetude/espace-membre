"""EB-025: the reason of a cancellation, read from bureau.v_annulations_seances.

The test database has no schema bureau (it belongs to the EB): the fixture `cancellations`
creates bureau.session_cancellations and bureau.v_annulations_seances as the EB migration
does (supabase/migrations/202612311500_annulations_seances.sql of Espace-Bureau), with
SELECT on the view only for em_api, then drops them.
"""
import uuid
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import text

from app.core.cache import list_cache
from app.models.location import Location
from app.models.session import Session as SessionModel
from app.services.session_status import SESSION_TIMEZONE
from tests.conftest import auth_headers, make_user, test_engine

REASON = "Salle indisponible ce soir-là, la séance est reportée."

CANCELLATIONS_SCHEMA = """
CREATE SCHEMA bureau;
CREATE TABLE bureau.session_cancellations (
  session_id uuid PRIMARY KEY REFERENCES public.sessions(id) ON DELETE CASCADE,
  reason text NOT NULL CHECK (btrim(reason) <> ''),
  cancelled_by uuid NOT NULL REFERENCES public.users(id),
  cancelled_at timestamptz NOT NULL DEFAULT now()
);
CREATE VIEW bureau.v_annulations_seances WITH (security_invoker = false) AS
SELECT c.session_id, c.reason, c.cancelled_at
FROM bureau.session_cancellations c
JOIN public.sessions s ON s.id = c.session_id
WHERE s.status = 'cancelled';
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'em_api') THEN
    GRANT USAGE ON SCHEMA bureau TO em_api;
    GRANT SELECT ON bureau.v_annulations_seances TO em_api;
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
def cancellations(db):
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))
        connection.execute(text(CANCELLATIONS_SCHEMA))
    yield
    db.close()
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))


def make_session(db, status="upcoming", location=None):
    session = SessionModel(
        id=uuid.uuid4(),
        title="Séance de test",
        theme="La liberté",
        type="workshop",
        date=(datetime.now(SESSION_TIMEZONE) + timedelta(days=5)).date(),
        start_time=time(19, 0),
        end_time=time(21, 0),
        max_participants=10,
        registered=0,
        status=status,
        location_id=location.id if location else None,
    )
    db.add(session)
    db.commit()
    return session


def eb_cancels(db, session, reason=REASON):
    """What the EB does: status on public.sessions, reason in bureau.session_cancellations."""
    canceller = make_user(db, role="super_admin")
    db.query(SessionModel).filter(SessionModel.id == session.id).update({"status": "cancelled"})
    db.commit()
    with test_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO bureau.session_cancellations (session_id, reason, cancelled_by) VALUES (:s, :r, :u)"),
            {"s": str(session.id), "r": reason, "u": str(canceller.id)},
        )


def detail(client, session, viewer):
    response = client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(viewer))
    assert response.status_code == 200, response.text
    return response.json()["data"]


def listed(client, viewer):
    response = client.get("/api/v1/sessions", params={"limit": 50}, headers=auth_headers(viewer))
    assert response.status_code == 200, response.text
    return {item["id"]: item for item in response.json()["data"]["data"]}


def test_reason_given_by_the_eb_is_shown(client, db, cancellations):
    member = make_user(db)
    session = make_session(db)
    eb_cancels(db, session)

    shown = detail(client, session, member)
    assert shown["status"] == "cancelled" and shown["cancellationReason"] == REASON
    assert listed(client, member)[str(session.id)]["cancellationReason"] == REASON


def test_session_cancelled_by_the_old_admin_has_no_reason(client, db, cancellations):
    member = make_user(db)
    session = make_session(db, status="cancelled")  # no row in the view

    shown = detail(client, session, member)
    assert shown["status"] == "cancelled" and shown["cancellationReason"] is None


def test_reopened_session_shows_no_old_reason(client, db, cancellations):
    """A row stays in bureau.session_cancellations, but the view only lists cancelled sessions."""
    member = make_user(db)
    session = make_session(db)
    eb_cancels(db, session)
    db.query(SessionModel).filter(SessionModel.id == session.id).update({"status": "upcoming"})
    db.commit()

    shown = detail(client, session, member)
    assert shown["status"] == "upcoming" and shown["cancellationReason"] is None


def test_without_the_view_the_session_still_shows_cancelled(client, db):
    member = make_user(db)
    session = make_session(db, status="cancelled")
    shown = detail(client, session, member)
    assert shown["status"] == "cancelled" and shown["cancellationReason"] is None


def test_room_without_gps_position_is_accepted(client, db):
    """A room the EB saves with a new address loses its position (SEANCES_API, EB)."""
    member = make_user(db)
    room = Location(id=uuid.uuid4(), name="Salle du quartier", address="1 rue de l'Exemple, 75000 Paris")
    db.add(room)
    db.commit()
    session = make_session(db, location=room)

    shown = detail(client, session, member)
    assert shown["location"]["address"] == "1 rue de l'Exemple, 75000 Paris"
    assert shown["location"]["latitude"] is None and shown["location"]["longitude"] is None
    assert str(session.id) in listed(client, member)
    upcoming = client.get("/api/v1/dashboard/member", headers=auth_headers(member)).json()["data"]["upcomingSessions"]
    assert upcoming[0]["location"]["latitude"] is None
