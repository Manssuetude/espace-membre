"""EM-040: what a guest can reach is limited to their own séance, and nothing is reachable
without logging in apart from the login and invitation endpoints."""
import re
import uuid
from datetime import date, time

import pytest

from app.main import app
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.work_group import WorkGroup
from tests.conftest import auth_headers, make_user


def make_session(db, title):
    session = SessionModel(
        id=uuid.uuid4(),
        title=title,
        type="workshop",
        date=date.today(),
        start_time=time(19, 0),
        end_time=time(21, 0),
        max_participants=30,
        registered=0,
        status="upcoming",
    )
    db.add(session)
    db.commit()
    return session


def invite(db, session, guest):
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    session.registered += 1
    db.commit()


@pytest.fixture
def scene(db):
    mine, other = make_session(db, "Ma séance"), make_session(db, "Autre séance")
    guest = make_user(db, role="guest")
    invite(db, mine, guest)
    return guest, mine, other


# --- no anonymous access beyond login and invitations ----------------------------------------------

PUBLIC_BY_DESIGN = {
    ("POST", "/api/v1/auth/send-otp"),
    ("POST", "/api/v1/auth/verify-otp"),
    ("POST", "/api/v1/auth/send-otp-invite"),
    ("POST", "/api/v1/auth/register-guest"),
    ("GET", "/api/v1/invites/validate/{code}"),
    ("GET", "/api/v1/calendar/feed/{token}.ics"),  # a calendar app has no login: the private token is the key
}


def test_no_route_answers_without_a_token_except_login_and_invitations(client):
    """Cron routes have their own secret and are covered by the scheduler tests."""
    some_id = str(uuid.uuid4())
    open_routes = set()
    for route in app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/v1") or path.startswith("/api/v1/cron") or "/cron/" in path:
            continue
        for method in sorted(getattr(route, "methods", set()) - {"HEAD", "OPTIONS"}):
            url = re.sub(r"\{[^}]+\}", some_id, path)
            body = {"json": {}} if method in ("POST", "PATCH", "PUT") else {}
            if client.request(method, url, **body).status_code not in (401, 403, 405):
                open_routes.add((method, path))

    assert open_routes == PUBLIC_BY_DESIGN


def test_anonymous_cannot_read_work_groups_or_locations(client, scene):
    _, mine, _ = scene

    assert client.get(f"/api/v1/sessions/{mine.id}/groups").status_code in (401, 403)
    assert client.get("/api/v1/locations").status_code in (401, 403)


# --- work groups -------------------------------------------------------------------------------------


def add_group(db, session, name="Groupe A"):
    group = WorkGroup(id=uuid.uuid4(), session_id=session.id, name=name, letter="A", color="primary")
    db.add(group)
    db.commit()
    return group


def test_guest_reads_the_groups_of_their_own_séance(client, db, scene):
    guest, mine, _ = scene
    add_group(db, mine)

    response = client.get(f"/api/v1/sessions/{mine.id}/groups", headers=auth_headers(guest))

    assert response.status_code == 200
    assert [g["name"] for g in response.json()["data"]] == ["Groupe A"]


def test_guest_cannot_read_the_groups_of_another_séance(client, db, scene):
    guest, _, other = scene
    add_group(db, other, "Secret")

    response = client.get(f"/api/v1/sessions/{other.id}/groups", headers=auth_headers(guest))

    assert response.status_code == 404
    assert "Secret" not in response.text


def test_members_read_the_groups_of_any_séance(client, db, scene):
    _, _, other = scene
    add_group(db, other)

    response = client.get(f"/api/v1/sessions/{other.id}/groups", headers=auth_headers(make_user(db)))

    assert response.status_code == 200
    assert len(response.json()["data"]) == 1


# --- the rest of the guest's world ----------------------------------------------------------------------


def test_guest_sees_only_their_own_séance(client, scene):
    guest, mine, other = scene
    headers = auth_headers(guest)

    assert client.get(f"/api/v1/sessions/{mine.id}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/sessions/{other.id}", headers=headers).status_code == 404
    listed = client.get("/api/v1/sessions", headers=headers).json()["data"]["data"]
    assert [s["title"] for s in listed] == ["Ma séance"]


def test_guest_cannot_join_or_leave_other_séances(client, scene):
    guest, _, other = scene
    headers = auth_headers(guest)

    assert client.post(f"/api/v1/sessions/{other.id}/register", headers=headers).status_code == 403
    assert client.delete(f"/api/v1/sessions/{other.id}/register", headers=headers).status_code == 400


GUEST_REACHABLE = {
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/auth/me"),
    ("GET", "/api/v1/users/me"),
    ("PATCH", "/api/v1/users/me"),
    ("GET", "/api/v1/sessions"),
    ("GET", "/api/v1/sessions/{session_id}"),
    ("GET", "/api/v1/sessions/{session_id}/groups"),
    ("DELETE", "/api/v1/sessions/{session_id}/register"),
    ("POST", "/api/v1/attendance/scan"),
    ("GET", "/api/v1/obligations"),  # answers "nothing to do" to a guest
    # A guest can subscribe to the calendar of the séances they are invited to
    ("GET", "/api/v1/calendar/subscription"),
    ("POST", "/api/v1/calendar/subscription/rotate"),
    # Data rights and the photo apply to guests too (the POST routes answer 422 to an empty body)
    ("GET", "/api/v1/users/me/export"),
    ("DELETE", "/api/v1/users/me/avatar"),
    ("GET", "/api/v1/invites/validate/{code}"),
}


def test_the_whole_reachable_surface_of_a_guest_is_pinned(client, db, scene):
    """Every route a guest with a live séance can get an answer from. A new route that is open
    to guests by accident makes this fail and has to be decided on purpose."""
    guest, mine, _ = scene
    reachable = set()
    for route in app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/v1") or "/cron/" in path or path.startswith("/api/v1/cron"):
            continue
        for method in sorted(getattr(route, "methods", set()) - {"HEAD", "OPTIONS"}):
            if (method, path) == ("DELETE", "/api/v1/sessions/{session_id}/register"):
                reachable.add((method, path))  # exercised above; calling it here would unregister the guest
                continue
            url = re.sub(r"\{[^}]+\}", str(mine.id), path)
            kwargs = {"headers": auth_headers(guest)}
            if method in ("POST", "PATCH", "PUT"):
                kwargs["json"] = {}
            if method == "POST" and path == "/api/v1/auth/logout":
                reachable.add((method, path))  # would revoke the token it is called with
                continue
            if method == "POST" and path == "/api/v1/attendance/scan":
                reachable.add((method, path))  # needs a real code: covered by the attendance tests
                continue
            if client.request(method, url, **kwargs).status_code not in (401, 403, 404, 405, 422):
                reachable.add((method, path))

    assert reachable == GUEST_REACHABLE
