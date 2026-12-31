"""EM-023, decision of 31/12: a guest may give their opinion during the week after their
session. The exception covers the rating route only (POST /sessions/{id}/rate), for a guest
registered and marked present (same rule as a member, EM-020). Everything else stays closed
once the session is over, as with EM-023.
"""
from datetime import timedelta

import pytest

from app.api.v1 import auth as auth_routes
from app.core.cache import list_cache
from app.models.session import SessionRegistration
from tests.conftest import auth_headers, make_user, record_attendance
from tests.test_em020_ratings import ended_session, rate


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


@pytest.fixture
def sent_codes(monkeypatch):
    sent = []
    monkeypatch.setattr(auth_routes, "send_otp_email_task", lambda delivery: sent.append(delivery))
    return sent


def guest_of(db, session, attended=True):
    guest = make_user(db, role="guest")
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    db.commit()
    if attended:
        record_attendance(session, guest)  # present: a row of session_attendances (EM-017)
    return guest


def login(client, guest, sent_codes):
    assert client.post("/api/v1/auth/send-otp", json={"email": guest.email}).status_code == 200
    return client.post("/api/v1/auth/verify-otp", json={"email": guest.email, "otp": sent_codes[-1].code})


def test_the_guest_gives_their_opinion_the_day_after_the_session(client, db, sent_codes):
    session = ended_session(db, timedelta(days=1))
    guest = guest_of(db, session)

    # The login by code still works, and says which session the token is for.
    response = login(client, guest, sent_codes)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["guestRatingSession"] == {"id": str(session.id), "title": session.title}
    headers = {"Authorization": f"Bearer {data['accessToken']}"}

    response = client.post(f"/api/v1/sessions/{session.id}/rate", json={"rating": 5}, headers=headers)
    assert response.status_code == 200
    db.expire_all()
    registration = db.query(SessionRegistration).filter_by(session_id=session.id, user_id=guest.id).one()
    assert registration.rating == 5

    # Once the opinion is given, there is nothing left for them: login refused.
    response = login(client, guest, sent_codes)
    assert response.status_code == 403


def test_the_guest_is_refused_after_seven_days(client, db, sent_codes):
    session = ended_session(db, timedelta(days=8))
    guest = guest_of(db, session)
    assert rate(client, session, guest).status_code == 401
    assert login(client, guest, sent_codes).status_code == 403


def test_the_guest_still_cannot_open_the_directory_nor_the_session(client, db):
    session = ended_session(db, timedelta(days=1))
    guest = guest_of(db, session)
    headers = auth_headers(guest)
    for path in ("/api/v1/users", "/api/v1/users/me", f"/api/v1/sessions/{session.id}", "/api/v1/sessions"):
        assert client.get(path, headers=headers).status_code == 401, path
    # The rating route is the only one open to them.
    assert rate(client, session, guest).status_code == 200


def test_an_absent_or_not_registered_guest_cannot_give_an_opinion(client, db, sent_codes):
    session = ended_session(db, timedelta(days=1))
    absent = guest_of(db, session, attended=False)
    assert rate(client, session, absent).status_code == 401
    assert login(client, absent, sent_codes).status_code == 403

    # Present at one session does not open the rating of another one.
    other = ended_session(db, timedelta(days=2))
    present = guest_of(db, session)
    assert rate(client, other, present).status_code == 403


def test_the_normal_guest_access_is_unchanged_before_the_session(client, db, sent_codes):
    session = ended_session(db, timedelta(days=-3), status="upcoming")
    guest = guest_of(db, session, attended=False)
    response = login(client, guest, sent_codes)
    assert response.status_code == 200
    assert response.json()["data"]["guestRatingSession"] is None
    # Not marked present yet: no opinion, as for a member.
    assert rate(client, session, guest).status_code == 403
