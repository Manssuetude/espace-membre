"""Status of the sessions computed at read time, in Paris time (EM-016, statuses step).

The Espace Bureau creates and cancels the sessions. The EM computes their status when it
reads them and never writes public.sessions back: neither the status nor the old counters
(registered, attendance_rate). A session cancelled in the EB shows as cancelled, and a
session created in the EB shows at the next read (no cache on the member side).
"""
import uuid
from datetime import date, datetime, time, timedelta

import pytest

from app.core.cache import dashboard_cache, list_cache
from app.models.session import Session as SessionModel, SessionRegistration
from app.services.invite_service import InviteService
from app.services.session_status import SESSION_TIMEZONE, session_status, status_expression
from tests.conftest import auth_headers, make_user, record_attendance

PARIS = SESSION_TIMEZONE


@pytest.fixture(autouse=True)
def _fresh_caches():
    list_cache.clear()
    dashboard_cache.clear()
    yield
    list_cache.clear()
    dashboard_cache.clear()


def at(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=PARIS)


def make_session(db, day, start=None, end=None, status="upcoming", title="Séance de test"):
    session = SessionModel(
        id=uuid.uuid4(),
        title=title,
        theme="La liberté",
        type="workshop",
        date=day,
        start_time=start,
        end_time=end,
        max_participants=10,
        registered=0,
        status=status,
    )
    db.add(session)
    db.commit()
    return session


def stored(db, session):
    """The row as stored, read again from the database."""
    db.expire_all()
    row = db.query(SessionModel).filter(SessionModel.id == session.id).one()
    return row.status, row.updated_at, row.registered, row.attendance_rate


def now_paris():
    return datetime.now(PARIS)


# ---------------------------------------------------------------- the rule, in Paris time


class _S:
    """A session without the database, for the pure rule."""

    def __init__(self, day, start=None, end=None, status="upcoming"):
        self.date, self.start_time, self.end_time, self.status = day, start, end, status


@pytest.mark.parametrize("month", [1, 7])  # winter (UTC+1) and summer (UTC+2)
def test_status_follows_paris_time_around_start_and_end(month):
    s = _S(date(2026, month, 15), time(19, 0), time(21, 0))
    assert session_status(s, at(2026, month, 15, 18, 59)) == "upcoming"
    assert session_status(s, at(2026, month, 15, 19, 0)) == "ongoing"
    assert session_status(s, at(2026, month, 15, 21, 0)) == "ongoing"
    assert session_status(s, at(2026, month, 15, 21, 1)) == "completed"
    assert session_status(s, at(2026, month, 14, 23, 59)) == "upcoming"
    assert session_status(s, at(2026, month, 16, 0, 0)) == "completed"


@pytest.mark.parametrize("month", [1, 7])
def test_midnight_is_paris_midnight_not_utc(month):
    """Just after midnight in Paris it is still the day before in UTC."""
    yesterday = _S(date(2026, month, 15))  # no times: lasts the whole day
    just_after_midnight = at(2026, month, 16, 0, 30)
    assert session_status(yesterday, just_after_midnight) == "completed"
    tomorrow = _S(date(2026, month, 16))
    assert session_status(tomorrow, at(2026, month, 15, 23, 30)) == "upcoming"
    # Given in UTC, the same moments give the same answers.
    from zoneinfo import ZoneInfo

    utc = ZoneInfo("UTC")
    assert session_status(yesterday, just_after_midnight.astimezone(utc)) == "completed"


def test_cancelled_stays_cancelled_and_stored_completed_is_ignored():
    future = date(2026, 7, 20)
    now = at(2026, 7, 15, 12)
    assert session_status(_S(future, status="cancelled"), now) == "cancelled"
    assert session_status(_S(date(2026, 7, 1), status="cancelled"), now) == "cancelled"
    # A v1 status left in the column does not count: only the date does.
    assert session_status(_S(future, status="completed"), now) == "upcoming"
    assert session_status(_S(date(2026, 7, 1), status="upcoming"), now) == "completed"


def test_sql_expression_gives_the_same_status_as_python(db):
    now = at(2026, 7, 15, 20, 0)
    today = now.date()
    sessions = [
        make_session(db, today, time(19, 0), time(21, 0)),  # ongoing
        make_session(db, today, time(21, 30), time(23, 0)),  # upcoming
        make_session(db, today, time(17, 0), time(19, 30)),  # completed
        make_session(db, today),  # upcoming, no times
        make_session(db, today, None, time(22, 0)),  # ongoing, end only
        make_session(db, today, time(18, 0), None),  # ongoing, start only
        make_session(db, today - timedelta(days=1), time(19, 0), time(21, 0)),  # completed
        make_session(db, today + timedelta(days=1), status="completed"),  # upcoming
        make_session(db, today + timedelta(days=1), status="cancelled"),  # cancelled
        make_session(db, None, status="upcoming"),  # not scheduled
    ]
    computed = dict(
        db.query(SessionModel.id, status_expression(now)).filter(
            SessionModel.id.in_([s.id for s in sessions])
        ).all()
    )
    for s in sessions:
        assert computed[s.id] == session_status(s, now), (s.date, s.start_time, s.end_time, s.status)


# ---------------------------------------------------------------- no write at read time


def test_reading_never_writes_public_sessions(client, db):
    member = make_user(db)
    past = make_session(db, now_paris().date() - timedelta(days=3), time(19, 0), time(21, 0))
    future_left_completed = make_session(
        db, now_paris().date() + timedelta(days=3), time(19, 0), time(21, 0), status="completed"
    )
    before = {s.id: stored(db, s) for s in (past, future_left_completed)}

    headers = auth_headers(member)
    listed = client.get("/api/v1/sessions", params={"limit": 50}, headers=headers)
    assert listed.status_code == 200, listed.text
    statuses = {item["id"]: item["status"] for item in listed.json()["data"]["data"]}
    assert statuses[str(past.id)] == "completed"
    assert statuses[str(future_left_completed.id)] == "upcoming"
    for s in (past, future_left_completed):
        assert client.get(f"/api/v1/sessions/{s.id}", headers=headers).status_code == 200
    assert client.get("/api/v1/dashboard/member", headers=headers).status_code == 200

    assert {s.id: stored(db, s) for s in (past, future_left_completed)} == before


def test_status_filter_uses_the_computed_status(client, db):
    member = make_user(db)
    past = make_session(db, now_paris().date() - timedelta(days=3), time(19, 0), time(21, 0))
    future = make_session(db, now_paris().date() + timedelta(days=3), time(19, 0), time(21, 0), status="completed")
    cancelled = make_session(db, now_paris().date() + timedelta(days=4), status="cancelled")

    def ids(status):
        response = client.get("/api/v1/sessions", params={"status": status, "limit": 50}, headers=auth_headers(member))
        assert response.status_code == 200, response.text
        return {item["id"] for item in response.json()["data"]["data"]}

    assert ids("upcoming") == {str(future.id)}
    assert ids("completed") == {str(past.id)}
    assert ids("cancelled") == {str(cancelled.id)}
    assert ids("autre") == set()


# ---------------------------------------------------------------- cancelled in the EB


def test_session_cancelled_in_the_eb_shows_cancelled(client, db):
    member = make_user(db)
    session = make_session(db, now_paris().date() + timedelta(days=5), time(19, 0), time(21, 0))
    headers = auth_headers(member)
    assert client.get("/api/v1/dashboard/member", headers=headers).json()["data"]["upcomingSessions"]

    # The EB cancels it.
    db.query(SessionModel).filter(SessionModel.id == session.id).update({"status": "cancelled"})
    db.commit()

    detail = client.get(f"/api/v1/sessions/{session.id}", headers=headers).json()["data"]
    assert detail["status"] == "cancelled"
    assert detail["cancellationReason"] is None  # until the EB's view gives it
    assert detail["registrationOpen"] is False
    assert client.post(f"/api/v1/sessions/{session.id}/register", headers=headers).status_code == 400
    upcoming = client.get("/api/v1/dashboard/member", headers=headers).json()["data"]["upcomingSessions"]
    assert str(session.id) not in {s["id"] for s in upcoming}


# ---------------------------------------------------------------- created in the EB, no delay


def test_session_created_in_the_eb_shows_at_the_next_read(client, db):
    member = make_user(db)
    headers = auth_headers(member)
    assert client.get("/api/v1/sessions", headers=headers).json()["data"]["data"] == []
    assert client.get("/api/v1/dashboard/member", headers=headers).json()["data"]["upcomingSessions"] == []

    # The EB creates a session, straight in the database.
    session = make_session(db, now_paris().date() + timedelta(days=2), time(19, 0), time(21, 0))

    listed = client.get("/api/v1/sessions", headers=headers).json()["data"]["data"]
    assert [item["id"] for item in listed] == [str(session.id)]
    upcoming = client.get("/api/v1/dashboard/member", headers=headers).json()["data"]["upcomingSessions"]
    assert [item["id"] for item in upcoming] == [str(session.id)]
    assert upcoming[0]["registered"] == 0


# ---------------------------------------------------------------- old counters


def test_attendance_and_guest_paths_no_longer_write_the_counters(client, db):
    admin = make_user(db, role="super_admin")
    member = make_user(db)
    guest = make_user(db, role="guest")
    session = make_session(db, now_paris().date() - timedelta(days=1), time(19, 0), time(21, 0))
    before = stored(db, session)

    # v1 admin marks a member present (creates the registration).
    marked = client.post(
        f"/api/v1/sessions/{session.id}/attendance/{member.id}",
        json={"attended": True},
        headers=auth_headers(admin),
    )
    assert marked.status_code == 200, marked.text
    # A guest is added to the session (invitation path).
    assert InviteService(db).add_session_to_guest(str(guest.id), str(session.id)) is True

    assert stored(db, session) == before  # status, updated_at, registered, attendance_rate
    assert db.query(SessionRegistration).filter(SessionRegistration.session_id == session.id).count() == 2

    detail = client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(admin)).json()["data"]
    assert detail["registered"] == 2
    # EM-017: presences are read in session_attendances; the v1 admin still writes
    # session_registrations.attended, which no longer counts.
    assert detail["attendanceRate"] is None
    record_attendance(session, member)  # as the EB or the QR scan does
    detail = client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(admin)).json()["data"]
    assert detail["attendanceRate"] == 50.0  # 1 present out of 2, computed at read time
