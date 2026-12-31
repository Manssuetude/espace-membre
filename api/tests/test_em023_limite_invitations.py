"""A guest gets at most 3 invitations, plus the exceptions the EB grants: the EM reads
public.guest_invitation_counts (remaining) and refuses a 4th one, in every invitation path of
the EM (create_invite, its approval of a request, add_session_to_guest, the request itself)."""
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.models.guest import GuestLimitException
from app.models.invitation_request import InvitationRequest
from app.models.session import SessionRegistration
from app.models.session_invite import SessionInvite
from app.services.guest_limit import GUEST_LIMIT_REACHED, invitations_remaining
from tests.conftest import auth_headers, make_user, test_engine
from tests.test_em023_acces_invite import make_session, now_paris

# Same definition as the migration d8e9f0a1b2c3 (create_all makes no views).
VIEW = """
CREATE VIEW public.guest_invitation_counts WITH (security_invoker = true) AS
SELECT g.id AS guest_user_id, g.received, 3 + g.extra AS invitation_limit,
       GREATEST(3 + g.extra - g.received, 0) AS remaining
FROM (
    SELECT u.id,
           (SELECT count(*) FROM public.session_invites si
            WHERE lower(si.email) = lower(u.email) AND si.status <> 'cancelled')::integer AS received,
           (SELECT COALESCE(sum(e.extra_invitations), 0) FROM public.guest_limit_exceptions e
            WHERE e.guest_user_id = u.id)::integer AS extra
    FROM public.users u WHERE u.role = 'guest'
) g
"""


@pytest.fixture(scope="module", autouse=True)
def view():
    with test_engine.begin() as connection:
        connection.execute(text("DROP VIEW IF EXISTS public.guest_invitation_counts"))
        connection.execute(text(VIEW))
        connection.execute(text(
            "DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'em_api') THEN "
            "GRANT SELECT ON public.guest_invitation_counts TO em_api; END IF; END $$"
        ))
    yield
    with test_engine.begin() as connection:
        connection.execute(text("DROP VIEW IF EXISTS public.guest_invitation_counts"))


def guest_with_invitations(db, count, status="used"):
    guest = make_user(db, role="guest")
    for _ in range(count):
        session = make_session(db, now_paris() - timedelta(days=30))
        db.add(SessionInvite(code=uuid.uuid4().hex[:16], email=guest.email, session_id=session.id,
                             expires_at=datetime.utcnow() + timedelta(days=7), status=status))
    db.commit()
    return guest


def test_the_remaining_comes_from_the_view(db):
    assert invitations_remaining(db, guest_with_invitations(db, 2).email) == 1
    assert invitations_remaining(db, guest_with_invitations(db, 3).email) == 0
    assert invitations_remaining(db, guest_with_invitations(db, 3, status="cancelled").email) == 3
    assert invitations_remaining(db, "nouveau@example.com") is None


def test_a_fourth_invitation_is_refused(client, db):
    guest = guest_with_invitations(db, 3)
    admin = make_user(db, role="super_admin")
    session = make_session(db, now_paris() + timedelta(days=5))
    response = client.post(
        "/api/v1/invites", json={"email": guest.email, "sessionId": str(session.id)}, headers=auth_headers(admin)
    )
    assert response.status_code == 400
    assert response.json()["detail"] == GUEST_LIMIT_REACHED
    assert db.query(SessionInvite).filter(SessionInvite.session_id == session.id).count() == 0


def test_a_third_invitation_still_goes(client, db):
    guest = guest_with_invitations(db, 2)
    admin = make_user(db, role="super_admin")
    session = make_session(db, now_paris() + timedelta(days=5))
    response = client.post(
        "/api/v1/invites", json={"email": guest.email, "sessionId": str(session.id)}, headers=auth_headers(admin)
    )
    assert response.status_code == 200, response.text


def test_add_session_to_guest_is_refused_too(client, db):
    guest = guest_with_invitations(db, 3)
    admin = make_user(db, role="super_admin")
    session = make_session(db, now_paris() + timedelta(days=5))
    response = client.post(
        f"/api/v1/invites/guests/{guest.id}/sessions", json={"sessionId": str(session.id)}, headers=auth_headers(admin)
    )
    assert response.status_code == 400
    assert response.json()["detail"] == GUEST_LIMIT_REACHED
    assert db.query(SessionRegistration).filter(SessionRegistration.session_id == session.id).count() == 0


def test_an_exception_of_the_eb_opens_one_more(client, db):
    guest = guest_with_invitations(db, 3)
    granter = make_user(db, role="super_admin")
    with test_engine.begin() as connection:  # written by the EB
        connection.execute(GuestLimitException.__table__.insert().values(
            guest_user_id=guest.id, extra_invitations=1, granted_by=granter.id, reason="Intégration en cours"
        ))
    assert invitations_remaining(db, guest.email) == 1
    session = make_session(db, now_paris() + timedelta(days=5))
    response = client.post(
        f"/api/v1/invites/guests/{guest.id}/sessions", json={"sessionId": str(session.id)}, headers=auth_headers(granter)
    )
    assert response.status_code == 200, response.text


def test_a_member_request_for_such_a_guest_is_refused(client, db):
    guest = guest_with_invitations(db, 3)
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=5))
    response = client.post(
        "/api/v1/invites/requests",
        json={"email": guest.email, "fullName": "Toto Invité", "reason": "Curieux", "sessionId": str(session.id)},
        headers=auth_headers(member),
    )
    assert response.status_code == 400
    assert response.json()["detail"] == GUEST_LIMIT_REACHED
    assert db.query(InvitationRequest).filter(InvitationRequest.session_id == session.id).count() == 0


def test_approving_a_request_for_such_a_guest_is_refused_and_leaves_it_pending(client, db):
    guest = guest_with_invitations(db, 3)
    member, admin = make_user(db), make_user(db, role="super_admin")
    session = make_session(db, now_paris() + timedelta(days=5))
    request = InvitationRequest(email=guest.email, full_name="Toto Invité", reason="Curieux",
                                session_id=session.id, requested_by=member.id, status="pending")
    db.add(request)
    db.commit()
    response = client.post(
        f"/api/v1/invites/requests/{request.id}/review", json={"action": "approve"}, headers=auth_headers(admin)
    )
    assert response.status_code == 400
    assert GUEST_LIMIT_REACHED in response.json()["detail"]
    db.expire_all()
    assert db.get(InvitationRequest, request.id).status == "pending"
