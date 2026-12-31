"""EM-020: an opinion on a session, optional, anonymous, within a week after its end.

The opinion stays on the member's registration row (one each), but the API never
returns its author, and public.sessions (EB) is not written.
"""
import json
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.cache import list_cache
from app.models.session import Session as SessionModel, SessionRegistration
from app.services.session_service import SESSION_TIMEZONE
from tests.conftest import auth_headers, make_user, record_attendance, test_engine


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def now_paris():
    return datetime.now(SESSION_TIMEZONE).replace(tzinfo=None, microsecond=0)


def ended_session(db, ended_ago: timedelta, status="completed"):
    end = now_paris() - ended_ago
    start = end - timedelta(hours=2)
    session = SessionModel(
        id=uuid.uuid4(), title="Séance passée", type="workshop", date=end.date(),
        start_time=start.time() if start.date() == end.date() else None, end_time=end.time(),
        max_participants=20, registered=0, status=status,
    )
    db.add(session)
    db.commit()
    return session


def attendee(db, session, attended=True):
    """Registered; present means a row of session_attendances (EM-017)."""
    user = make_user(db)
    db.add(SessionRegistration(session_id=session.id, user_id=user.id))
    db.commit()
    if attended:
        record_attendance(session, user)
    return user


def rate(client, session, member, rating=4, comment=None):
    body = {"rating": rating} | ({"comment": comment} if comment is not None else {})
    return client.post(f"/api/v1/sessions/{session.id}/rate", json=body, headers=auth_headers(member))


def test_opinion_is_recorded_and_anonymous(client, db):
    session = ended_session(db, timedelta(days=1))
    member = attendee(db, session)
    member.first_name, member.last_name = "Toto", "Avisé"
    db.commit()

    assert rate(client, session, member, 5, "Très bonne séance").status_code == 200

    db.expire_all()
    row = db.query(SessionRegistration).filter_by(session_id=session.id, user_id=member.id).one()
    assert (row.rating, row.comment) == (5, "Très bonne séance")

    # Neither another member nor a v1 admin sees who gave it.
    for reader in (make_user(db), make_user(db, role="super_admin")):
        data = client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(reader)).json()["data"]
        ratings_text = json.dumps({k: data.get(k) for k in ("ratings", "userRating", "averageGrade")})
        assert str(member.id) not in ratings_text and "Avisé" not in ratings_text
        assert data["averageGrade"] == 5.0
    admin_view = client.get(
        f"/api/v1/sessions/{session.id}", headers=auth_headers(make_user(db, role="super_admin"))
    ).json()["data"]
    assert admin_view["ratings"] == [{"rating": 5, "comment": "Très bonne séance"}]


def test_comment_is_optional(client, db):
    session = ended_session(db, timedelta(hours=3))
    member = attendee(db, session)
    assert rate(client, session, member, 3).status_code == 200


def test_opinion_refused_after_one_week(client, db):
    session = ended_session(db, timedelta(days=7, hours=1))
    member = attendee(db, session)
    data = client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(member)).json()["data"]
    assert data["ratingOpen"] is False

    response = rate(client, session, member)
    assert response.status_code == 400 and "délai" in response.json()["detail"]
    db.expire_all()
    assert db.query(SessionRegistration).filter_by(session_id=session.id, user_id=member.id).one().rating is None


def test_opinion_open_until_the_last_day(client, db):
    session = ended_session(db, timedelta(days=6, hours=23))
    member = attendee(db, session)
    assert client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(member)).json()["data"]["ratingOpen"]
    assert rate(client, session, member).status_code == 200


def test_second_opinion_is_refused(client, db):
    session = ended_session(db, timedelta(days=1))
    member = attendee(db, session)
    assert rate(client, session, member, 2).status_code == 200
    assert rate(client, session, member, 5).status_code == 409
    db.expire_all()
    assert db.query(SessionRegistration).filter_by(session_id=session.id, user_id=member.id).one().rating == 2


def test_absent_or_not_registered_cannot_give_an_opinion(client, db):
    session = ended_session(db, timedelta(days=1))
    absent = attendee(db, session, attended=False)
    stranger = make_user(db)
    assert rate(client, session, absent).status_code == 403
    assert rate(client, session, stranger).status_code == 403


def test_no_opinion_before_the_end_nor_on_a_cancelled_session(client, db):
    upcoming = ended_session(db, -timedelta(days=2), status="upcoming")  # ends in two days
    cancelled = ended_session(db, timedelta(days=1), status="cancelled")
    for session in (upcoming, cancelled):
        member = attendee(db, session)
        assert rate(client, session, member).status_code == 400


def test_opinion_never_writes_the_sessions_table(client, db):
    session = ended_session(db, timedelta(days=1))
    member = attendee(db, session)
    query = text("SELECT average_grade, updated_at FROM public.sessions WHERE id = :id")
    with test_engine.connect() as connection:
        before = connection.execute(query, {"id": session.id}).one()
    assert rate(client, session, member).status_code == 200
    with test_engine.connect() as connection:
        assert connection.execute(query, {"id": session.id}).one() == before
