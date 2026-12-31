"""EM-021: resources of the sessions, published by the commissions that hold the capability.

No proposal and no validation any more: a member of a commission with
publish_session_resources publishes a resource attached to a session, visible at once;
the comptes rendus (kind minutes) need publish_minutes. Read by session and by theme.
Fictitious data only.
"""
import uuid
from datetime import date, datetime, timedelta

import pytest

from app.models.commission import Commission, CommissionMember
from app.models.session import Session as SessionModel
from tests.conftest import auth_headers, grant_capability, make_user


def make_session(db, theme="La liberté", days=-7, title="Séance"):
    session = SessionModel(id=uuid.uuid4(), title=title, type="workshop", theme=theme,
                           date=date.today() + timedelta(days=days), max_participants=20, status="upcoming")
    db.add(session)
    db.commit()
    return session


def make_publisher(db, capability="publish_session_resources", name="Ressources", revoked=False, left=False, status="active"):
    """A member of a test commission « Ressources » that holds the capability (EB-010)."""
    user = make_user(db)
    commission = Commission(id=uuid.uuid4(), name=name, status=status,
                            created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=user.id,
                            left_at=datetime.utcnow() if left else None))
    db.commit()
    grant_capability(commission.id, capability, granted_by=user.id,
                     revoked_at=datetime.utcnow() if revoked else None)
    return user


def publish(client, user, session_id, kind=None, title="Texte de la séance"):
    data = {"title": title, "description": "Lecture", "type": "file", "link": "https://example.com/texte.pdf"}
    if session_id is not None:
        data["sessionId"] = str(session_id)
    if kind:
        data["kind"] = kind
    return client.post("/api/v1/resources", data=data, headers=auth_headers(user))


def listed(client, user, **params):
    response = client.get("/api/v1/resources", params=params, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    return response.json()["data"]["data"]


def test_a_member_of_the_resources_commission_publishes_visible_at_once(client, db):
    publisher, reader = make_publisher(db), make_user(db)
    session = make_session(db)
    assert listed(client, reader, sessionId=str(session.id)) == []  # read once (no stale cache)

    response = publish(client, publisher, session.id)
    assert response.status_code == 200, response.text
    created = response.json()["data"]
    assert created["kind"] == "session_resource" and created["status"] == "approved"
    assert created["sessionId"] == str(session.id)

    seen = listed(client, reader, sessionId=str(session.id))
    assert [r["id"] for r in seen] == [created["id"]]


def test_another_member_has_no_button_and_the_api_refuses(client, db):
    member = make_user(db)
    session = make_session(db)
    rights = client.get("/api/v1/resources/permissions", headers=auth_headers(member)).json()["data"]
    assert rights == {"canPublishResources": False, "canPublishMinutes": False}
    assert publish(client, member, session.id).status_code == 403
    assert listed(client, member, sessionId=str(session.id)) == []


def test_the_publisher_sees_its_rights(client, db):
    publisher = make_publisher(db)
    rights = client.get("/api/v1/resources/permissions", headers=auth_headers(publisher)).json()["data"]
    assert rights == {"canPublishResources": True, "canPublishMinutes": False}


@pytest.mark.parametrize("session_id", [None, "", "   "])
def test_a_resource_without_session_is_refused(client, db, session_id):
    response = publish(client, make_publisher(db), session_id)
    assert response.status_code == 400
    assert "rattachée à une séance" in response.json()["detail"]


def test_a_resource_on_an_unknown_session_is_refused(client, db):
    assert publish(client, make_publisher(db), uuid.uuid4()).status_code == 400


def test_minutes_need_publish_minutes(client, db):
    session = make_session(db)
    assert publish(client, make_publisher(db), session.id, kind="minutes").status_code == 403
    secretary = make_publisher(db, capability="publish_minutes", name="Secrétariat")
    response = publish(client, secretary, session.id, kind="minutes", title="Compte rendu")
    assert response.status_code == 200 and response.json()["data"]["kind"] == "minutes"
    assert publish(client, secretary, session.id).status_code == 403  # not a session resource
    assert [r["title"] for r in listed(client, make_user(db), kind="minutes")] == ["Compte rendu"]


def test_unknown_kind_is_refused(client, db):
    assert publish(client, make_publisher(db), make_session(db).id, kind="autre").status_code == 400


@pytest.mark.parametrize("case", [{"revoked": True}, {"left": True}, {"status": "archived"}])
def test_no_right_without_a_live_capability(client, db, case):
    assert publish(client, make_publisher(db, **case), make_session(db).id).status_code == 403


def test_the_commission_updates_and_removes_any_of_its_resources(client, db):
    author, colleague, other = make_publisher(db), make_publisher(db, name="Ressources bis"), make_user(db)
    session = make_session(db)
    resource_id = publish(client, author, session.id).json()["data"]["id"]
    url = f"/api/v1/resources/{resource_id}"

    assert client.patch(url, json={"title": "x"}, headers=auth_headers(other)).status_code == 403
    response = client.patch(url, json={"title": "Texte révisé"}, headers=auth_headers(colleague))
    assert response.status_code == 200 and response.json()["data"]["title"] == "Texte révisé"
    assert client.patch(url, json={"sessionId": ""}, headers=auth_headers(colleague)).status_code == 400

    assert client.delete(url, headers=auth_headers(other)).status_code == 403
    assert client.delete(url, headers=auth_headers(colleague)).status_code == 200
    assert client.get(url, headers=auth_headers(other)).status_code == 404
    assert client.delete(url, headers=auth_headers(colleague)).status_code == 404


def test_browse_by_session_and_by_theme(client, db):
    publisher, reader = make_publisher(db), make_user(db)
    liberty, justice = make_session(db, theme="La liberté"), make_session(db, theme="La justice", days=-14)
    publish(client, publisher, liberty.id, title="Sur la liberté")
    publish(client, publisher, justice.id, title="Sur la justice")

    assert [r["title"] for r in listed(client, reader, theme="la liberté")] == ["Sur la liberté"]
    themes = client.get("/api/v1/resources/themes", headers=auth_headers(reader)).json()["data"]
    assert themes == ["La justice", "La liberté"]
    history = client.get("/api/v1/resources/sessions/history", params={"theme": "La justice"},
                         headers=auth_headers(reader)).json()["data"]["data"]
    assert [g["session"]["id"] for g in history] == [str(justice.id)]
    assert [r["title"] for r in history[0]["resources"]] == ["Sur la justice"]


def test_the_edit_screen_of_the_member_saves_title_description_and_link(client, db):
    """What « Modifier » of a resource card sends (EM-021, member side since EM-026)."""
    publisher, reader = make_publisher(db), make_user(db)
    session = make_session(db)
    resource_id = publish(client, publisher, session.id).json()["data"]["id"]
    edit = {"title": "Texte relu", "description": "Lecture avant la séance", "link": "https://example.com/v2.pdf"}
    response = client.patch(f"/api/v1/resources/{resource_id}", json=edit, headers=auth_headers(publisher))
    assert response.status_code == 200, response.text
    shown = client.get(f"/api/v1/resources/{resource_id}", headers=auth_headers(reader)).json()["data"]
    assert {key: shown[key] for key in edit} == edit
    assert shown["sessionId"] == str(session.id)
