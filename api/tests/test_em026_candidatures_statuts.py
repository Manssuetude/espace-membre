"""EM-026, applications and statuses step.

The Espace Bureau now decides the applications (EB-023) and suspends or reactivates a
member (EB-022, public.users.status). The EM keeps no route that writes either, and a
member suspended by the EB can neither log in nor appear in the directory.
"""
import uuid
from datetime import datetime

import pytest

import app.api.v1.auth as auth_routes
from app.core.cache import list_cache
from app.models.commission import Commission, CommissionApplication
from app.models.user import User
from app.services.auth_service import ACCOUNT_SUSPENDED_MESSAGE
from tests.conftest import auth_headers, make_user


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


@pytest.fixture
def sent_codes(monkeypatch):
    sent = []
    monkeypatch.setattr(auth_routes, "send_otp_email_task", lambda delivery: sent.append(delivery))
    return sent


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


def listed_ids(client, viewer, **params):
    response = client.get("/api/v1/users", params={"limit": 100, **params}, headers=auth_headers(viewer))
    assert response.status_code == 200, response.text
    return {member["id"] for member in response.json()["data"]["data"]}


# ---------------------------------------------------------------- applications


def test_application_decision_routes_are_gone(client, db, resend):
    super_admin = make_user(db, role="super_admin")
    applicant = make_user(db, role="member")
    commission = make_commission(db, leader=super_admin)
    applied = client.post(
        f"/api/v1/commissions/{commission.id}/apply",
        json={"reason": "Je souhaite rejoindre la commission."},
        headers=auth_headers(applicant),
    )
    assert applied.status_code == 200, applied.text
    application_id = applied.json()["data"]["id"]

    base = f"/api/v1/commissions/{commission.id}/applications"
    headers = auth_headers(super_admin)
    assert client.get(base, headers=headers).status_code in (404, 405)
    assert client.post(f"{base}/{application_id}/approve", headers=headers).status_code in (404, 405)
    assert client.post(f"{base}/{application_id}/reject", json={}, headers=headers).status_code in (404, 405)

    db.expire_all()
    still = db.query(CommissionApplication).filter(CommissionApplication.id == application_id).one()
    assert still.status == "pending" and still.reviewed_by_id is None


def test_commission_detail_never_lists_the_applications_of_others(client, db, resend):
    leader = make_user(db, role="super_admin")
    applicant = make_user(db, role="member")
    commission = make_commission(db, leader=leader)
    client.post(
        f"/api/v1/commissions/{commission.id}/apply",
        json={"reason": "Je souhaite rejoindre la commission."},
        headers=auth_headers(applicant),
    )
    detail = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(leader)).json()["data"]
    assert detail.get("applications") is None


# ---------------------------------------------------------------- statuses


def test_status_routes_are_gone(client, db):
    super_admin = make_user(db, role="super_admin")
    member = make_user(db, role="member")
    headers = auth_headers(super_admin)
    assert client.post(f"/api/v1/users/{member.id}/suspend", headers=headers).status_code in (404, 405)
    assert client.post(f"/api/v1/users/{member.id}/unsuspend", headers=headers).status_code in (404, 405)
    assert client.delete(f"/api/v1/users/{member.id}", headers=headers).status_code in (404, 405)

    db.expire_all()
    still = db.query(User).filter(User.id == member.id).one()
    assert still.status == "active"


def test_the_v1_admin_can_no_longer_update_a_member(client, db):
    """EM-026: the Espace Bureau suspends and reactivates (EB-022); the coordinates of a member
    are changed by the member only (EB-021)."""
    super_admin = make_user(db, role="super_admin")
    member = make_user(db, role="member")
    response = client.patch(
        f"/api/v1/users/{member.id}",
        json={"status": "suspended", "bio": "Nouvelle bio"},
        headers=auth_headers(super_admin),
    )
    assert response.status_code in (404, 405)
    db.expire_all()
    still = db.query(User).filter(User.id == member.id).one()
    assert still.status == "active" and still.bio != "Nouvelle bio"


def test_member_suspended_by_the_eb_cannot_log_in_nor_appear_in_the_directory(client, db, sent_codes):
    viewer = make_user(db)
    member = make_user(db, role="member")
    token_headers = auth_headers(member)
    assert str(member.id) in listed_ids(client, viewer)
    assert client.get("/api/v1/users/me", headers=token_headers).status_code == 200

    # The EB suspends: it only writes public.users.status (EB-022).
    db.query(User).filter(User.id == member.id).update({"status": "suspended"})
    db.commit()
    list_cache.clear()

    # The session already open stops working...
    assert client.get("/api/v1/users/me", headers=token_headers).status_code == 401
    # ...and a new login gives the reason, never a token.
    assert client.post("/api/v1/auth/send-otp", json={"email": member.email}).status_code == 200
    response = client.post("/api/v1/auth/verify-otp", json={"email": member.email, "otp": sent_codes[-1].code})
    assert response.status_code == 403
    assert response.json()["detail"] == ACCOUNT_SUSPENDED_MESSAGE
    assert "accessToken" not in response.text

    # Absent from the directory, whatever the filter asked.
    for status in (None, "all", "active", "suspended"):
        params = {"status": status} if status else {}
        assert str(member.id) not in listed_ids(client, viewer, **params)
