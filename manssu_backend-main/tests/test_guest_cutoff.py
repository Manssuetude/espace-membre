"""EM-042 (decided on 7 December): a guest's access ends at 23:00 on the day of their séance,
whether or not they were validated as a member that day, and not right when the séance ends."""
import uuid
from datetime import date, datetime, time, timedelta

import pytest

from app.models.session import Session as SessionModel, SessionRegistration
from app.services.session_service import GUEST_ACCESS_CUTOFF, SESSION_TIMEZONE, SessionService
from tests.conftest import auth_headers, make_user

DAY = date(2026, 12, 15)


def at(hour, minute=0, day=DAY):
    return datetime.combine(day, time(hour, minute), tzinfo=SESSION_TIMEZONE)


def make_session(db, start=time(19, 0), end=time(21, 0), day=DAY, status="upcoming"):
    session = SessionModel(
        id=uuid.uuid4(),
        title="Séance",
        type="workshop",
        date=day,
        start_time=start,
        end_time=end,
        max_participants=30,
        registered=0,
        status=status,
    )
    db.add(session)
    db.commit()
    return session


def invited_guest(db, *sessions):
    guest = make_user(db, role="guest")
    for session in sessions:
        db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
        session.registered += 1
    db.commit()
    return guest


def has_access(db, guest, now):
    return SessionService(db).guest_has_access(str(guest.id), now=now)


def test_the_cutoff_is_23h():
    assert GUEST_ACCESS_CUTOFF == time(23, 0)


def test_access_lasts_after_the_séance_ends_until_23h(db):
    guest = invited_guest(db, make_session(db, end=time(21, 0)))

    assert has_access(db, guest, at(20, 0))  # during the séance
    assert has_access(db, guest, at(21, 30))  # the séance is over, not yet 23h
    assert has_access(db, guest, at(22, 59))


def test_access_is_cut_at_23h_whatever_happened(db):
    guest = invited_guest(db, make_session(db, end=time(21, 0)))

    assert not has_access(db, guest, at(23, 0, ) + timedelta(seconds=1))
    assert not has_access(db, guest, at(23, 30))


def test_access_is_still_cut_the_next_morning(db):
    guest = invited_guest(db, make_session(db))

    assert not has_access(db, guest, at(0, 30, day=DAY + timedelta(days=1)))


def test_the_day_before_the_séance_is_covered_too(db):
    guest = invited_guest(db, make_session(db))

    assert has_access(db, guest, at(10, 0, day=DAY - timedelta(days=1)))
    assert has_access(db, guest, at(8, 0))


def test_a_séance_running_past_23h_is_not_cut_in_the_middle(db):
    guest = invited_guest(db, make_session(db, start=time(21, 0), end=time(23, 45)))

    assert has_access(db, guest, at(23, 30))
    assert not has_access(db, guest, at(23, 50))


def test_a_séance_crossing_midnight_keeps_access_until_it_ends(db):
    guest = invited_guest(db, make_session(db, start=time(22, 0), end=time(1, 0)))

    assert has_access(db, guest, at(23, 30))
    assert has_access(db, guest, at(0, 30, day=DAY + timedelta(days=1)))
    assert not has_access(db, guest, at(1, 30, day=DAY + timedelta(days=1)))


def test_without_an_end_time_the_cutoff_is_23h(db):
    guest = invited_guest(db, make_session(db, end=None))

    assert has_access(db, guest, at(22, 30))
    assert not has_access(db, guest, at(23, 15))


def test_a_séance_with_no_date_yet_keeps_access(db):
    session = make_session(db)
    session.date = None
    db.commit()
    guest = invited_guest(db, session)

    assert has_access(db, guest, at(23, 59, day=DAY + timedelta(days=30)))


def test_another_upcoming_séance_keeps_the_access_open(db):
    today = make_session(db)
    next_week = make_session(db, day=DAY + timedelta(days=7))
    guest = invited_guest(db, today, next_week)

    assert has_access(db, guest, at(23, 45))


def test_a_cancelled_séance_gives_no_access(db):
    guest = invited_guest(db, make_session(db, status="cancelled"))

    assert not has_access(db, guest, at(12, 0))


# --- end to end: the real request path -------------------------------------------------------------------


def test_a_validated_member_is_not_cut_at_23h(client, db):
    """Promoting the guest to member ends the guest regime: no cutoff applies to a member."""
    member = make_user(db, role="member")
    old = make_session(db, day=date.today() - timedelta(days=30), status="completed")
    db.add(SessionRegistration(session_id=old.id, user_id=member.id))
    db.commit()

    assert client.get("/api/v1/sessions", headers=auth_headers(member)).status_code == 200


def test_a_guest_whose_séance_is_long_over_is_refused_on_the_api(client, db):
    guest = invited_guest(db, make_session(db, day=date.today() - timedelta(days=3), status="completed"))

    assert client.get("/api/v1/sessions", headers=auth_headers(guest)).status_code == 401
