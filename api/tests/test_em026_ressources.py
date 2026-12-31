"""EM-026: the v1 admin of the resources left the EM. Since EM-021 a resource is published at
once by a commission that holds the capability, which also edits and removes it: nothing is
pending, and nobody else writes."""
import uuid
from datetime import datetime

from app.models.resource import Resource
from tests.conftest import auth_headers, make_user
from tests.test_em021_ressources import make_session


def test_the_admin_routes_are_gone(client, db):
    headers = auth_headers(make_user(db, role="super_admin"))
    some_id = uuid.uuid4()
    # Falls on GET /{resource_id}: an id that is not a UUID is unknown.
    assert client.get("/api/v1/resources/pending", headers=headers).status_code == 404
    assert client.post("/api/v1/resources/admin/create", headers=headers).status_code in (404, 405)
    assert client.patch(f"/api/v1/resources/{some_id}/status", json={"status": "approved"},
                        headers=headers).status_code in (404, 405)


def test_the_lists_only_show_published_resources(client, db):
    """`status` no longer opens the pending or rejected ones, to anyone."""
    session = make_session(db)
    for title, status in [("Publiée", "approved"), ("Refusée", "rejected"), ("Ancienne proposition", "pending")]:
        db.add(Resource(id=uuid.uuid4(), title=title, description="d", type="link", link="https://example.com",
                        status=status, session_id=session.id, created_at=datetime.utcnow(), updated_at=datetime.utcnow()))
    db.commit()
    for role in ("member", "super_admin"):
        headers = auth_headers(make_user(db, role=role))
        for status in ("all", "pending", "rejected", "approved"):
            items = client.get("/api/v1/resources", params={"status": status}, headers=headers).json()["data"]["data"]
            assert [r["title"] for r in items] == ["Publiée"], (role, status)
        groups = client.get("/api/v1/resources/sessions/history", params={"resourceStatus": "rejected"},
                            headers=headers).json()["data"]["data"]
        assert [r["title"] for g in groups for r in g["resources"]] == ["Publiée"], role
