"""EM-017: the EM reads the presences in public.session_attendances (source of truth),
never session_registrations.attended (v1 flag, copied at the MEP)."""
from datetime import timedelta

import pytest

from app.core.cache import dashboard_cache, list_cache
from app.models.session import SessionRegistration
from app.services.dashboard_service import _participation_rate
from app.services.user_service import UserService
from tests.conftest import auth_headers, make_user, record_attendance
from tests.test_em020_ratings import ended_session, rate


@pytest.fixture(autouse=True)
def _fresh_caches():
    list_cache.clear()
    dashboard_cache.clear()
    yield
    list_cache.clear()
    dashboard_cache.clear()


def register(db, session, attended_flag=False):
    user = make_user(db)
    db.add(SessionRegistration(session_id=session.id, user_id=user.id, attended=attended_flag))
    db.commit()
    return user


def test_the_old_flag_alone_gives_no_right_to_an_opinion(client, db):
    session = ended_session(db, timedelta(days=1))
    flagged = register(db, session, attended_flag=True)
    assert rate(client, session, flagged).status_code == 403
    record_attendance(session, flagged, method="qr")
    assert rate(client, session, flagged).status_code == 200


def test_rate_history_and_participation_read_session_attendances(client, db):
    session = ended_session(db, timedelta(days=2))
    present, flagged_only = register(db, session), register(db, session, attended_flag=True)
    record_attendance(session, present)

    admin = make_user(db, role="super_admin")
    detail = client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(admin)).json()["data"]
    assert detail["attendanceRate"] == 50.0
    attended = {a["id"]: a["attended"] for a in detail["attendants"]}
    assert attended == {str(present.id): True, str(flagged_only.id): False}

    own = client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(present)).json()["data"]
    assert own["attended"] is True

    history = UserService(db).get_user_by_id(str(flagged_only.id), include_history=True)
    assert [h["attended"] for h in history.sessionAttendanceHistory] == [False]
    assert history.sessionsCount == 0
    assert UserService(db).get_user_by_id(str(present.id), include_history=True).sessionsCount == 1

    assert _participation_rate(db) == 50
