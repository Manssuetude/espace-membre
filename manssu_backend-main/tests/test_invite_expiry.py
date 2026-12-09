"""EM-047: an invitation link that was not used within a week expires on its own."""
import uuid
from datetime import date, datetime, time, timedelta

from app.models.session import Session as SessionModel
from app.models.session_invite import SessionInvite
from app.services import scheduler
from app.services.invite_service import INVITE_VALIDITY, InviteService
from tests.conftest import auth_headers, make_user


def make_session(db):
    session = SessionModel(
        id=uuid.uuid4(), title="Séance", type="workshop", date=date.today() + timedelta(days=30),
        start_time=time(19, 0), end_time=time(21, 0), max_participants=30, registered=0, status="upcoming",
    )
    db.add(session)
    db.commit()
    return session


def make_invite(db, session, expires_in, status="pending", email=None):
    invite = SessionInvite(
        id=uuid.uuid4(),
        code=uuid.uuid4().hex[:16],
        email=email or f"{uuid.uuid4().hex[:8]}@example.com",
        session_id=session.id,
        expires_at=datetime.utcnow() + expires_in,
        status=status,
    )
    db.add(invite)
    db.commit()
    return invite


def test_the_validity_is_one_week():
    assert INVITE_VALIDITY == timedelta(days=7)


def test_new_invites_expire_after_a_week(client, db, monkeypatch):
    admin = make_user(db, role="admin")
    session = make_session(db)

    response = client.post(
        "/api/v1/invites", json={"email": "guest@example.com", "sessionId": str(session.id)}, headers=auth_headers(admin)
    )

    assert response.status_code == 200, response.text
    invite = db.query(SessionInvite).one()
    remaining = invite.expires_at - datetime.utcnow()
    assert timedelta(days=6, hours=23) < remaining <= timedelta(days=7)


def test_unused_invites_past_their_date_are_marked_expired(db):
    session = make_session(db)
    stale = make_invite(db, session, timedelta(days=-1))
    fresh = make_invite(db, session, timedelta(days=3))

    expired = InviteService(db).expire_stale_invites()

    assert expired == 1
    db.refresh(stale), db.refresh(fresh)
    assert (stale.status, fresh.status) == ("expired", "pending")


def test_used_and_cancelled_invites_are_left_alone(db):
    session = make_session(db)
    used = make_invite(db, session, timedelta(days=-10), status="used")
    cancelled = make_invite(db, session, timedelta(days=-10), status="cancelled")

    assert InviteService(db).expire_stale_invites() == 0

    db.refresh(used), db.refresh(cancelled)
    assert (used.status, cancelled.status) == ("used", "cancelled")


def test_running_twice_expires_nothing_more(db):
    session = make_session(db)
    make_invite(db, session, timedelta(days=-1))
    service = InviteService(db)

    assert service.expire_stale_invites() == 1
    assert service.expire_stale_invites() == 0


def test_an_invite_expiring_right_now_is_not_yet_expired(db):
    session = make_session(db)
    now = datetime.utcnow()
    edge = make_invite(db, session, timedelta(0))
    edge.expires_at = now
    db.commit()

    assert InviteService(db).expire_stale_invites(now=now) == 0


def test_an_expired_link_can_be_replaced_by_a_new_invite_for_the_same_person(client, db):
    admin = make_user(db, role="admin")
    session = make_session(db)
    stale = make_invite(db, session, timedelta(days=-1), email="again@example.com")
    InviteService(db).expire_stale_invites()

    response = client.post(
        "/api/v1/invites", json={"email": "again@example.com", "sessionId": str(session.id)}, headers=auth_headers(admin)
    )

    assert response.status_code == 200, response.text
    assert db.query(SessionInvite).filter_by(status="pending").count() == 1


def test_the_expired_link_is_refused_when_opened(client, db):
    session = make_session(db)
    stale = make_invite(db, session, timedelta(days=-1))
    InviteService(db).expire_stale_invites()

    response = client.get(f"/api/v1/invites/validate/{stale.code}")

    body = response.json()
    assert body["valid"] is False
    assert body["message"] == "Cette invitation a expiré"


def test_the_job_is_registered_and_reports_the_count(db):
    import app.main  # noqa: F401  (importing the app registers the jobs)

    session = make_session(db)
    make_invite(db, session, timedelta(days=-2))

    outcomes = scheduler.run_jobs(db, only="expire_invites")

    assert outcomes["expire_invites"].ok is True
    assert outcomes["expire_invites"].detail == {"expired": 1}
