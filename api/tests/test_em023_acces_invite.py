"""EM-023: limited guest access. The EM is for confirmed members; a guest reaches only the
session they are invited to and its resources, while it is upcoming or ongoing (status
computed in Paris time). Access closes at the end and opens again with a new invitation.
Everything else is refused by the server. Fictitious data only.
"""
import uuid
from datetime import datetime, timedelta

import pytest

from app.main import app
from app.models.resource import Resource
from app.models.session import Session as SessionModel, SessionRegistration
from app.services.session_service import SESSION_TIMEZONE
from tests.conftest import auth_headers, make_user


def now_paris():
    return datetime.now(SESSION_TIMEZONE).replace(tzinfo=None)


def make_session(db, start, hours=2, status="upcoming", title="Séance"):
    end = start + timedelta(hours=hours)
    session = SessionModel(id=uuid.uuid4(), title=title, type="workshop", date=start.date(),
                           start_time=start.time(), end_time=end.time(), max_participants=30, status=status)
    db.add(session)
    db.commit()
    return session


def invite(db, session, guest):
    """What the invitation link does: a registration of the guest."""
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    db.commit()


def add_resource(db, session, title="Texte"):
    db.add(Resource(id=uuid.uuid4(), title=title, description="Lecture", type="file",
                    link="https://example.com/texte.pdf", status="approved", session_id=session.id))
    db.commit()


def test_a_guest_calling_the_directory_is_refused(client, db):
    guest, member = make_user(db, role="guest"), make_user(db)
    invite(db, make_session(db, now_paris() + timedelta(days=3)), guest)
    headers = auth_headers(guest)
    assert client.get("/api/v1/users", headers=headers).status_code == 403
    assert client.get(f"/api/v1/users/{member.id}", headers=headers).status_code in (403, 404)
    assert client.get("/api/v1/users/me", headers=headers).status_code == 200


def test_the_guest_sees_its_session_and_its_resources_only(client, db):
    guest = make_user(db, role="guest")
    session = make_session(db, now_paris() + timedelta(days=3))
    other = make_session(db, now_paris() + timedelta(days=3), title="Autre")
    invite(db, session, guest)
    add_resource(db, session, "Texte de la séance")
    add_resource(db, other, "Texte d'une autre séance")
    headers = auth_headers(guest)

    detail = client.get(f"/api/v1/sessions/{session.id}", headers=headers)
    assert detail.status_code == 200
    data = detail.json()["data"]
    assert [r["title"] for r in data["resources"]] == ["Texte de la séance"]
    assert data["workGroups"] == [] and data["polls"] == [] and data["attendants"] == []
    assert client.get(f"/api/v1/sessions/{other.id}", headers=headers).status_code == 404
    # EM-071: the registrants of the session see its work groups, the guest included.
    assert client.get(f"/api/v1/sessions/{session.id}/groups", headers=headers).status_code == 200
    assert client.get(f"/api/v1/sessions/{other.id}/groups", headers=headers).status_code == 403
    assert client.get("/api/v1/resources", headers=headers).status_code == 403


def test_a_member_still_sees_groups_polls_and_attendants(client, db):
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=3))
    invite(db, session, member)
    data = client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(member)).json()["data"]
    assert len(data["attendants"]) == 1
    assert client.get(f"/api/v1/sessions/{session.id}/groups", headers=auth_headers(member)).status_code == 200


def test_access_during_the_session_then_closed_at_its_end(client, db):
    guest = make_user(db, role="guest")
    session = make_session(db, now_paris() - timedelta(hours=1))  # ongoing, ends in 1 h
    invite(db, session, guest)
    headers = auth_headers(guest)
    assert client.get(f"/api/v1/sessions/{session.id}", headers=headers).status_code == 200

    ended = now_paris() - timedelta(minutes=1)
    session.date, session.start_time, session.end_time = ended.date(), (ended - timedelta(hours=2)).time(), ended.time()
    db.commit()
    assert client.get(f"/api/v1/sessions/{session.id}", headers=headers).status_code == 401
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401


def test_a_cancelled_session_closes_the_access(client, db):
    guest = make_user(db, role="guest")
    invite(db, make_session(db, now_paris() + timedelta(days=3), status="cancelled"), guest)
    assert client.get("/api/v1/sessions", headers=auth_headers(guest)).status_code == 401


def test_a_new_invitation_opens_the_access_again_on_the_new_session_only(client, db):
    guest = make_user(db, role="guest")
    past = make_session(db, now_paris() - timedelta(days=7))
    invite(db, past, guest)
    headers = auth_headers(guest)
    assert client.get("/api/v1/sessions", headers=headers).status_code == 401

    future = make_session(db, now_paris() + timedelta(days=7))
    invite(db, future, guest)
    listed = client.get("/api/v1/sessions", headers=headers).json()["data"]["data"]
    assert [s["id"] for s in listed] == [str(future.id)]
    assert client.get(f"/api/v1/sessions/{past.id}", headers=headers).status_code == 404


GUEST_ALLOWED = {
    "/api/v1/users/me",
    "/api/v1/sessions",
    "/api/v1/auth/me",
    "/api/v1/auth/sessions",
}
PUBLIC = {"/api/health", "/api/v1/health", "/", "/health"}


def _get_routes_without_parameters():
    for route in app.routes:
        path = getattr(route, "path", "")
        if "GET" in getattr(route, "methods", set()) and "{" not in path and path.startswith("/api/v1/"):
            yield path


@pytest.mark.parametrize("path", sorted(set(_get_routes_without_parameters()) - GUEST_ALLOWED - PUBLIC))
def test_every_other_route_refuses_a_guest(client, db, path):
    """The rest of the EM is refused by the server, not only hidden by the web app."""
    guest = make_user(db, role="guest")
    invite(db, make_session(db, now_paris() + timedelta(days=3)), guest)
    response = client.get(path, headers=auth_headers(guest))
    assert response.status_code in (401, 403, 404, 405, 422), (path, response.status_code)
    if response.status_code == 422:
        pytest.fail(f"{path}: validation before the guest check")
