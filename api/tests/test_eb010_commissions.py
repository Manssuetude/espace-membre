"""EB-010: former members (left_at set) and the rights of the Awards.

The EB closes a commission_members row (left_at) instead of deleting it. In the EM,
only rows with an empty left_at are members; former rows stay, untouched, as history.
"""
import uuid
from datetime import datetime, timezone

import pytest

from app.core.cache import list_cache
from app.models.commission import Commission, CommissionMember
from app.services.award_service import can_manage_awards
from tests.conftest import auth_headers, grant_capability, make_award_manager_commission_member, make_user


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def make_commission(db, name="Communication", max_members=None, status="active", leader=None):
    commission = Commission(
        id=uuid.uuid4(),
        name=name,
        status=status,
        max_members=max_members,
        leader_id=leader.id if leader else None,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(commission)
    db.commit()
    return commission


def add_row(db, commission, user, left=False):
    row = CommissionMember(
        id=uuid.uuid4(),
        commission_id=commission.id,
        user_id=user.id,
        left_at=datetime.now(timezone.utc) if left else None,
    )
    db.add(row)
    db.commit()
    return row


def count(payload) -> int:
    """memberCount, serialized under its alias member_count by some routes (v1)."""
    return payload["memberCount"] if "memberCount" in payload else payload["member_count"]


def rows_of(db, commission, user):
    db.expire_all()
    return (
        db.query(CommissionMember)
        .filter(CommissionMember.commission_id == commission.id, CommissionMember.user_id == user.id)
        .all()
    )


@pytest.fixture
def setup(db):
    """A commission with one current member and one former member."""
    super_admin = make_user(db, role="super_admin")
    current = make_user(db, role="member")
    former = make_user(db, role="member")
    commission = make_commission(db, max_members=2)
    add_row(db, commission, current)
    former_row = add_row(db, commission, former, left=True)
    return super_admin, current, former, commission, former_row


# ----------------------------------------------------------------------
# Former members
# ----------------------------------------------------------------------


def test_former_member_is_absent_from_list_and_detail(client, db, setup):
    super_admin, current, former, commission, _ = setup

    listing = client.get("/api/v1/commissions", headers=auth_headers(current)).json()["data"]["data"]
    assert [count(c) for c in listing if c["id"] == str(commission.id)] == [1]

    detail = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(super_admin)).json()["data"]
    assert [m["user"]["id"] for m in detail["members"]] == [str(current.id)]
    assert count(detail) == 1

    as_former = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(former)).json()["data"]
    assert as_former["is_member"] is False  # alias of isMember
    as_current = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(current)).json()["data"]
    assert as_current["is_member"] is True


def test_former_member_is_absent_from_my_commissions(client, db, setup):
    _, current, former, commission, _ = setup

    assert client.get("/api/v1/commissions/me", headers=auth_headers(former)).json()["data"] == []
    mine = client.get("/api/v1/commissions/me", headers=auth_headers(current)).json()["data"]
    assert [(c["id"], count(c)) for c in mine] == [(str(commission.id), 1)]


def test_former_member_does_not_count_for_max_members(client, db, setup):
    super_admin, current, former, commission, former_row = setup
    newcomer = make_user(db, role="member")  # max_members = 2: 1 current + 1 former

    response = client.post(
        f"/api/v1/commissions/{commission.id}/members",
        json={"userId": str(newcomer.id)},
        headers=auth_headers(super_admin),
    )
    assert response.status_code == 200, response.text
    assert len(rows_of(db, commission, former)) == 1  # history untouched


def test_former_member_can_apply_again_and_be_approved(client, db, setup, resend):
    super_admin, current, former, commission, former_row = setup
    # Room for one more, even though three rows exist.
    db.query(Commission).filter(Commission.id == commission.id).update({"max_members": 2})
    db.commit()

    applied = client.post(
        f"/api/v1/commissions/{commission.id}/apply",
        json={"reason": "Je reviens dans la commission, avec plaisir."},
        headers=auth_headers(former),
    )
    assert applied.status_code == 200, applied.text
    application_id = applied.json()["data"]["id"]

    approved = client.post(
        f"/api/v1/commissions/{commission.id}/applications/{application_id}/approve",
        headers=auth_headers(super_admin),
    )
    assert approved.status_code == 200, approved.text

    rows = rows_of(db, commission, former)
    assert len(rows) == 2  # the former row, plus a new current one
    assert {r.id for r in rows if r.left_at is not None} == {former_row.id}
    assert len([r for r in rows if r.left_at is None]) == 1


def test_former_member_can_be_added_again_on_a_new_row(client, db, setup):
    super_admin, current, former, commission, former_row = setup

    response = client.post(
        f"/api/v1/commissions/{commission.id}/members",
        json={"userId": str(former.id)},
        headers=auth_headers(super_admin),
    )
    assert response.status_code == 200, response.text
    rows = rows_of(db, commission, former)
    assert len(rows) == 2
    assert former_row.id in {r.id for r in rows}


def test_former_member_can_be_assigned_leader_on_a_new_row(client, db, setup):
    super_admin, current, former, commission, former_row = setup

    response = client.put(
        f"/api/v1/commissions/{commission.id}/leader",
        json={"userId": str(former.id)},
        headers=auth_headers(super_admin),
    )
    assert response.status_code == 200, response.text
    rows = rows_of(db, commission, former)
    assert len(rows) == 2 and former_row.id in {r.id for r in rows}


def test_remove_member_targets_only_the_current_row(client, db, setup):
    super_admin, current, former, commission, former_row = setup
    # current also has an old row from an earlier stay
    old_row = add_row(db, commission, current, left=True)

    response = client.delete(
        f"/api/v1/commissions/{commission.id}/members/{current.id}", headers=auth_headers(super_admin)
    )
    assert response.status_code == 200, response.text
    rows = rows_of(db, commission, current)
    assert [r.id for r in rows] == [old_row.id]

    # A former member has no current row: nothing to remove, the history stays.
    again = client.delete(
        f"/api/v1/commissions/{commission.id}/members/{former.id}", headers=auth_headers(super_admin)
    )
    assert again.status_code == 400
    assert [r.id for r in rows_of(db, commission, former)] == [former_row.id]


def test_history_survives_a_commission_update(client, db, setup):
    super_admin, current, former, commission, former_row = setup

    response = client.patch(
        f"/api/v1/commissions/{commission.id}",
        json={"description": "Nouvelle description"},
        headers=auth_headers(super_admin),
    )
    assert response.status_code == 200, response.text
    assert [r.id for r in rows_of(db, commission, former)] == [former_row.id]


def test_filtered_relationship_never_deletes_history(db, setup):
    """active_members is view-only: loading and saving a commission keeps former rows."""
    _, current, former, commission, former_row = setup
    loaded = db.query(Commission).filter(Commission.id == commission.id).one()
    assert [m.user_id for m in loaded.active_members] == [current.id]
    loaded.description = "Touchée"
    db.commit()
    assert [r.id for r in rows_of(db, commission, former)] == [former_row.id]


# ----------------------------------------------------------------------
# Awards: the manage_awards capability, never the name
# ----------------------------------------------------------------------


def grant(db, commission, capability="manage_awards", revoked=False):
    granter = make_user(db, role="admin")
    grant_capability(
        commission.id, capability, granted_by=granter.id,
        revoked_at=datetime.now(timezone.utc) if revoked else None,
    )


def test_capability_gives_the_awards_whatever_the_name(client, db):
    manager = make_award_manager_commission_member(db, name="Événements")
    assert can_manage_awards(db, manager)
    response = client.get("/api/v1/awards/am-i-award-manager", headers=auth_headers(manager))
    assert response.json()["data"]["isManager"] is True


def test_access_kept_after_renaming(client, db):
    manager = make_award_manager_commission_member(db, name="Vie asso")
    commission = db.query(Commission).filter(Commission.name == "Vie asso").one()
    commission.name = "Vie associative et festivités"
    db.commit()
    assert can_manage_awards(db, manager)
    commission.name = "Animation"
    db.commit()
    assert can_manage_awards(db, manager)


def test_leader_with_capability_has_access_without_membership_row(db):
    leader = make_user(db, role="member")
    commission = make_commission(db, name="Animation", leader=leader)
    grant(db, commission)
    assert can_manage_awards(db, leader)


def test_vie_asso_name_without_capability_has_no_access(client, db):
    member = make_user(db, role="member")
    commission = make_commission(db, name="Vie asso")
    add_row(db, commission, member)
    assert not can_manage_awards(db, member)
    response = client.post(
        "/api/v1/awards/categories",
        json={"name": "Prix", "targetType": "member"},
        headers=auth_headers(member),
    )
    assert response.status_code == 403


def test_other_capability_gives_no_access(db):
    member = make_user(db, role="member")
    commission = make_commission(db, name="Vie asso")
    add_row(db, commission, member)
    grant(db, commission, capability="manage_session_plan")
    assert not can_manage_awards(db, member)


def test_revoked_capability_has_no_access(db):
    member = make_user(db, role="member")
    commission = make_commission(db, name="Vie asso")
    add_row(db, commission, member)
    grant(db, commission, revoked=True)
    assert not can_manage_awards(db, member)


def test_former_member_has_no_access(db):
    member = make_user(db, role="member")
    commission = make_commission(db, name="Vie asso")
    add_row(db, commission, member, left=True)
    grant(db, commission)
    assert not can_manage_awards(db, member)


def test_archived_commission_has_no_access(db):
    member = make_user(db, role="member")
    leader = make_user(db, role="member")
    commission = make_commission(db, name="Vie asso", status="archived", leader=leader)
    add_row(db, commission, member)
    grant(db, commission)
    assert not can_manage_awards(db, member)
    assert not can_manage_awards(db, leader)


def test_member_of_another_commission_has_no_access(db):
    manager = make_award_manager_commission_member(db)
    outsider = make_user(db, role="member")
    other = make_commission(db, name="Communication")
    add_row(db, other, outsider)
    assert can_manage_awards(db, manager)
    assert not can_manage_awards(db, outsider)


def test_admins_keep_access(db):
    assert can_manage_awards(db, make_user(db, role="admin"))
    assert can_manage_awards(db, make_user(db, role="super_admin"))


def test_no_award_right_reads_a_commission_name():
    """EB-010: no right depends on the name of a commission any more."""
    import inspect

    from app.services import award_service

    assert not hasattr(award_service, "AWARD_MANAGER_COMMISSION_PREFIX")
    source = inspect.getsource(award_service.can_manage_awards)
    assert "Commission.name" not in source
