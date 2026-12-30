"""EM-026 step 1: the administration of the commissions left the EM for the Espace Bureau.

What stays: the member pages (list, detail, apply, withdraw, « Mes commissions ») and,
until EB-023, the decision on applications (list, approve, reject).
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.cache import list_cache
from app.models.commission import Commission, CommissionMember
from tests.conftest import auth_headers, make_user


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def make_commission(db, leader=None):
    commission = Commission(
        id=uuid.uuid4(),
        name="Communication",
        status="active",
        leader_id=leader.id if leader else None,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(commission)
    db.commit()
    return commission


def add_row(db, commission, user, joined_at, left_at=None, role="member"):
    """A row as the EB writes it: joined_at naive UTC, left_at timestamptz."""
    row = CommissionMember(
        id=uuid.uuid4(),
        commission_id=commission.id,
        user_id=user.id,
        joined_at=joined_at,
        left_at=left_at.replace(tzinfo=timezone.utc) if left_at else None,
        role=role,
    )
    db.add(row)
    db.commit()
    return row


def joined_at_of(client, user, commission):
    mine = client.get("/api/v1/commissions/me", headers=auth_headers(user)).json()["data"]
    return [c["joined_at"] for c in mine if c["id"] == str(commission.id)]


# ----------------------------------------------------------------------
# Removed admin routes
# ----------------------------------------------------------------------

REMOVED = [
    ("post", "/api/v1/commissions", {"name": "Nouvelle commission"}),
    ("patch", "/api/v1/commissions/{id}", {"description": "Modifiée"}),
    ("delete", "/api/v1/commissions/{id}", None),
    ("put", "/api/v1/commissions/{id}/leader", {"userId": "{user}"}),
    ("delete", "/api/v1/commissions/{id}/leader", None),
    ("post", "/api/v1/commissions/{id}/members", {"userId": "{user}"}),
    ("delete", "/api/v1/commissions/{id}/members/{user}", None),
]


@pytest.mark.parametrize("caller_kind", ["super_admin", "leader"])
@pytest.mark.parametrize("method,path,body", REMOVED)
def test_admin_routes_are_gone(client, db, caller_kind, method, path, body):
    leader = make_user(db, role="member")
    other = make_user(db, role="member")
    commission = make_commission(db, leader=leader)
    add_row(db, commission, leader, datetime.utcnow(), role="leader")
    add_row(db, commission, other, datetime.utcnow())
    caller = make_user(db, role="super_admin") if caller_kind == "super_admin" else leader

    url = path.replace("{id}", str(commission.id)).replace("{user}", str(other.id))
    kwargs = {"headers": auth_headers(caller)}
    if body is not None:
        kwargs["json"] = {k: v.replace("{user}", str(other.id)) for k, v in body.items()}
    response = getattr(client, method)(url, **kwargs)

    assert response.status_code in (404, 405), (method, url, response.status_code)
    db.expire_all()
    still = db.query(Commission).filter(Commission.id == commission.id).one()
    assert still.name == "Communication" and still.leader_id == leader.id
    assert db.query(CommissionMember).filter(CommissionMember.commission_id == commission.id).count() == 2


def test_application_decision_routes_stay(client, db, resend):
    leader = make_user(db, role="member")
    applicant = make_user(db, role="member")
    other = make_user(db, role="member")
    commission = make_commission(db, leader=leader)
    add_row(db, commission, leader, datetime.utcnow(), role="leader")

    first = client.post(
        f"/api/v1/commissions/{commission.id}/apply",
        json={"reason": "Je souhaite rejoindre la commission."},
        headers=auth_headers(applicant),
    ).json()["data"]["id"]
    second = client.post(
        f"/api/v1/commissions/{commission.id}/apply",
        json={"reason": "Je souhaite aussi rejoindre la commission."},
        headers=auth_headers(other),
    ).json()["data"]["id"]

    listed = client.get(f"/api/v1/commissions/{commission.id}/applications", headers=auth_headers(leader))
    assert listed.status_code == 200 and listed.json()["data"]["total"] == 2
    # Same guards as before: a plain member cannot see or decide.
    assert client.get(
        f"/api/v1/commissions/{commission.id}/applications", headers=auth_headers(applicant)
    ).status_code == 403

    base = f"/api/v1/commissions/{commission.id}/applications"
    assert client.post(f"{base}/{first}/approve", headers=auth_headers(leader)).status_code == 200
    assert client.post(f"{base}/{second}/reject", json={}, headers=auth_headers(leader)).status_code == 200


def test_new_application_mail_links_to_the_member_page(client, db, resend):
    leader = make_user(db, role="member")
    applicant = make_user(db, role="member")
    commission = make_commission(db, leader=leader)

    response = client.post(
        f"/api/v1/commissions/{commission.id}/apply",
        json={"reason": "Je souhaite rejoindre la commission."},
        headers=auth_headers(applicant),
    )
    assert response.status_code == 200, response.text

    bodies = []
    for call in resend.calls:
        messages = call["json"] if isinstance(call["json"], list) else [call["json"]]
        bodies += [m.get("html", "") for m in messages if "Nouvelle candidature" in m.get("subject", "")]
    assert bodies, "no « Nouvelle candidature » mail"
    assert all(f"/association/commissions/{commission.id}" in html for html in bodies)
    assert not any("/admin/commissions" in html for html in bodies)


# ----------------------------------------------------------------------
# « Membre depuis » in « Mes commissions »
# ----------------------------------------------------------------------


def test_member_since_survives_role_changes(client, db):
    """Entry, then vice, then leader: the EB closes and opens a row each time."""
    user = make_user(db, role="member")
    commission = make_commission(db)
    entry = datetime(2026, 3, 1, 9, 0)
    to_vice = datetime(2026, 6, 15, 18, 30)
    to_leader = datetime(2026, 11, 2, 10, 0)
    add_row(db, commission, user, entry, left_at=to_vice)
    add_row(db, commission, user, to_vice, left_at=to_leader, role="vice")
    add_row(db, commission, user, to_leader, role="leader")

    assert joined_at_of(client, user, commission) == [entry.isoformat()]


def test_member_since_restarts_after_a_departure(client, db):
    user = make_user(db, role="member")
    commission = make_commission(db)
    first_stay = datetime(2025, 1, 10, 9, 0)
    left = datetime(2025, 9, 1, 12, 0)
    back = datetime(2026, 2, 1, 12, 0)
    add_row(db, commission, user, first_stay, left_at=left)
    add_row(db, commission, user, back)

    assert joined_at_of(client, user, commission) == [back.isoformat()]


def test_member_since_ignores_an_older_period_before_a_gap(client, db):
    """Old stay, departure, return, then a role change: the date is the return."""
    user = make_user(db, role="member")
    commission = make_commission(db)
    back = datetime(2026, 2, 1, 12, 0)
    promoted = back + timedelta(days=60)
    add_row(db, commission, user, datetime(2024, 5, 1), left_at=datetime(2025, 1, 1))
    add_row(db, commission, user, back, left_at=promoted)
    add_row(db, commission, user, promoted, role="vice")

    assert joined_at_of(client, user, commission) == [back.isoformat()]
