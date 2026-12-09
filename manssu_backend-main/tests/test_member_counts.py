"""EM-100: one definition of "members" for every counter. The dashboard, the admin users page and the
members management page used to count differently (94 against 48 on the real data)."""
import pytest

from app.services.member_counts import MemberCounts
from tests.conftest import auth_headers, make_user


@pytest.fixture
def population(db):
    """3 active members, 2 active admins, 1 suspended, 1 left, 1 deleted, 2 guests (one active)."""
    for _ in range(3):
        make_user(db)
    for _ in range(2):
        make_user(db, role="admin")
    make_user(db, status="suspended")
    make_user(db, status="left")
    make_user(db, status="deleted")
    make_user(db, role="guest")
    make_user(db, role="guest", status="suspended")


def test_the_canonical_counters(db, population):
    counts = MemberCounts(db).all()

    assert counts == {"active": 5, "suspended": 1, "left": 1, "total": 7, "administrators": 2, "guests": 2}


def test_guests_and_deleted_accounts_are_never_members(db, population):
    counts = MemberCounts(db)

    assert counts.active() == 5 and counts.total() == 7


def test_the_member_dashboard_agrees(client, db, population):
    viewer = make_user(db)

    stats = client.get("/api/v1/dashboard/member", headers=auth_headers(viewer)).json()["data"]["stats"]

    assert stats["activeMembers"] == 6  # the five of the population and the viewer


def test_the_admin_dashboard_agrees(client, db, population):
    admin = make_user(db, role="admin")

    data = client.get("/api/v1/dashboard/admin", headers=auth_headers(admin)).json()["data"]

    # Here "totalMembers" is the number the participation rates are computed over: the active members
    assert data["stats"]["totalMembers"] == 6  # the five of the population, and the admin who asks


def test_the_admin_users_page_agrees(client, db, population):
    admin = make_user(db, role="admin")

    stats = client.get("/api/v1/users", headers=auth_headers(admin)).json()["data"]["stats"]

    assert stats["activeMembers"] == 6 and stats["totalMembers"] == 8
    assert stats["administrators"] == 3 and stats["inactive"] == 1 and stats["guests"] == 2


def test_the_members_management_page_agrees(client, db, population):
    admin = make_user(db, role="admin")

    stats = client.get("/api/v1/members", headers=auth_headers(admin)).json()["data"]["stats"]

    assert stats["active"] == 6 and stats["suspended"] == 1 and stats["left"] == 1 and stats["administrators"] == 3


def test_what_a_member_sees_matches_what_an_admin_sees(client, db, population):
    member, admin = make_user(db), make_user(db, role="admin")

    as_member = client.get("/api/v1/users", headers=auth_headers(member)).json()["data"]["stats"]["activeMembers"]
    as_admin = client.get("/api/v1/users", headers=auth_headers(admin)).json()["data"]["stats"]["activeMembers"]

    assert as_member == as_admin == 7
