"""EM-105 (API): opening statistics of resources, per resource and per member, for admins only."""
import uuid
from datetime import date, datetime, timedelta

import pytest

from app.models.resource import Resource
from app.models.resource_view import ResourceView
from app.services.resource_stats_service import DEDUPE_WINDOW, ResourceStatsService
from tests.conftest import auth_headers, make_user

STATS = "/api/v1/resource-stats"


def make_resource(db, title="Ressource", status="approved"):
    resource = Resource(
        id=uuid.uuid4(), title=title, description="d", type="file", link="https://example.com/x", status=status,
    )
    db.add(resource)
    db.commit()
    return resource


def view(db, resource, user, minutes_ago=0):
    db.add(ResourceView(resource_id=resource.id, user_id=user.id, opened_at=datetime.utcnow() - timedelta(minutes=minutes_ago)))
    db.commit()


@pytest.fixture
def admin(db):
    return make_user(db, role="admin")


# --- recording -----------------------------------------------------------------------------------------------


def test_opening_a_resource_is_recorded(client, db):
    member, resource = make_user(db), make_resource(db)

    response = client.get(f"/api/v1/resources/{resource.id}", headers=auth_headers(member))

    assert response.status_code == 200
    (row,) = db.query(ResourceView).all()
    assert (row.resource_id, row.user_id) == (resource.id, member.id)


def test_opening_it_again_right_away_counts_once(client, db):
    member, resource = make_user(db), make_resource(db)

    for _ in range(3):
        client.get(f"/api/v1/resources/{resource.id}", headers=auth_headers(member))

    assert db.query(ResourceView).count() == 1


def test_opening_it_again_later_counts_again(db):
    member, resource = make_user(db), make_resource(db)
    service = ResourceStatsService(db)
    start = datetime(2026, 12, 10, 8, 0)

    assert service.record_open(resource.id, member, start) is True
    assert service.record_open(resource.id, member, start + DEDUPE_WINDOW / 2) is False
    assert service.record_open(resource.id, member, start + DEDUPE_WINDOW + timedelta(seconds=1)) is True


def test_a_failed_or_unknown_opening_records_nothing(client, db):
    member = make_user(db)

    response = client.get(f"/api/v1/resources/{uuid.uuid4()}", headers=auth_headers(member))

    assert response.status_code == 404
    assert db.query(ResourceView).count() == 0


def test_guests_are_not_tracked(db):
    guest, resource = make_user(db, role="guest"), make_resource(db)

    assert ResourceStatsService(db).record_open(resource.id, guest) is False
    assert db.query(ResourceView).count() == 0


# --- per resource ----------------------------------------------------------------------------------------------


def test_resources_are_listed_most_opened_first_with_unique_members(client, db, admin):
    popular, quiet, never = make_resource(db, "Populaire"), make_resource(db, "Calme"), make_resource(db, "Jamais ouverte")
    a, b = make_user(db), make_user(db)
    for _ in range(3):
        view(db, popular, a, minutes_ago=60)
    view(db, popular, b)
    view(db, quiet, a)

    data = client.get(f"{STATS}/resources", headers=auth_headers(admin)).json()["data"]

    assert [r["title"] for r in data["data"]] == ["Populaire", "Calme", "Jamais ouverte"]
    first = data["data"][0]
    assert (first["opens"], first["uniqueMembers"]) == (4, 2) and first["lastOpenedAt"]
    assert data["data"][2]["opens"] == 0 and data["data"][2]["lastOpenedAt"] is None


def test_unapproved_resources_are_not_listed(client, db, admin):
    make_resource(db, "En attente", status="pending")

    data = client.get(f"{STATS}/resources", headers=auth_headers(admin)).json()["data"]

    assert data["data"] == []


def test_the_period_narrows_the_figures(client, db, admin):
    resource, member = make_resource(db), make_user(db)
    view(db, resource, member, minutes_ago=60 * 24 * 10)
    view(db, resource, member, minutes_ago=5)
    today = date.today().isoformat()

    recent = client.get(f"{STATS}/resources?dateFrom={today}", headers=auth_headers(admin)).json()["data"]["data"][0]
    old = client.get(f"{STATS}/resources?dateTo={(date.today() - timedelta(days=5)).isoformat()}", headers=auth_headers(admin)).json()["data"]["data"][0]

    assert recent["opens"] == 1 and old["opens"] == 1


def test_the_list_is_paginated(client, db, admin):
    for i in range(5):
        make_resource(db, f"R{i}")

    page = client.get(f"{STATS}/resources?limit=2&page=3", headers=auth_headers(admin)).json()["data"]

    assert page["total"] == 5 and page["totalPages"] == 3 and len(page["data"]) == 1


# --- per member ------------------------------------------------------------------------------------------------------


def test_who_opened_a_resource(client, db, admin):
    resource = make_resource(db)
    keen, once = make_user(db), make_user(db)
    keen.first_name, keen.last_name = "Alix", "Assidu"
    db.commit()
    for minutes in (200, 100, 20):
        view(db, resource, keen, minutes_ago=minutes)
    view(db, resource, once)

    rows = client.get(f"{STATS}/resources/{resource.id}/members", headers=auth_headers(admin)).json()["data"]

    assert [r["name"] for r in rows][0] == "Alix Assidu" and rows[0]["opens"] == 3
    assert rows[1]["opens"] == 1 and rows[0]["firstOpenedAt"] < rows[0]["lastOpenedAt"]


def test_what_a_member_opened(client, db, admin):
    member = make_user(db)
    first, second = make_resource(db, "Premier"), make_resource(db, "Second")
    view(db, first, member, minutes_ago=300)
    view(db, first, member, minutes_ago=100)
    view(db, second, member)

    rows = client.get(f"{STATS}/members/{member.id}", headers=auth_headers(admin)).json()["data"]

    assert [(r["title"], r["opens"]) for r in rows] == [("Premier", 2), ("Second", 1)]


def test_unknown_resource_or_member_is_a_404(client, db, admin):
    headers = auth_headers(admin)

    assert client.get(f"{STATS}/resources/{uuid.uuid4()}/members", headers=headers).status_code == 404
    assert client.get(f"{STATS}/members/{uuid.uuid4()}", headers=headers).status_code == 404


# --- who can read it ---------------------------------------------------------------------------------------------------


def test_only_admins_can_read_the_statistics(client, db):
    member, resource = make_user(db), make_resource(db)
    headers = auth_headers(member)

    assert client.get(f"{STATS}/resources", headers=headers).status_code == 403
    assert client.get(f"{STATS}/resources/{resource.id}/members", headers=headers).status_code == 403
    assert client.get(f"{STATS}/members/{member.id}", headers=headers).status_code == 403
    assert client.get(f"{STATS}/resources").status_code in (401, 403)


# --- housekeeping -----------------------------------------------------------------------------------------------------------


def test_deleting_a_resource_removes_its_openings(client, db, admin):
    resource, member = make_resource(db), make_user(db)
    view(db, resource, member)

    response = client.delete(f"/api/v1/resources/{resource.id}", headers=auth_headers(admin))

    assert response.status_code == 200
    assert db.query(ResourceView).count() == 0


def test_the_personal_data_export_includes_the_openings(client, db):
    import json

    member, resource = make_user(db), make_resource(db)
    view(db, resource, member)

    data = json.loads(client.get("/api/v1/users/me/export", headers=auth_headers(member)).text)["data"]

    assert [v["resource_id"] for v in data["resource_views"]] == [str(resource.id)]
