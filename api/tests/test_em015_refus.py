"""EM-015: the member sees why the Espace Bureau rejected their application, and can apply again.

The EB decides (EB-023): it writes status = 'rejected', reviewed_by_id, reviewed_at and
rejection_reason on public.commission_applications. The EM only reads them, for the
applicant alone, and accepts a new application afterwards.
"""
import uuid
from datetime import datetime

import pytest

from app.core.cache import list_cache
from app.models.commission import Commission, CommissionApplication
from tests.conftest import auth_headers, make_user

REASON = "La commission est au complet pour cette saison."


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


@pytest.fixture
def rejected(db, resend, client):
    reviewer = make_user(db, role="super_admin")
    applicant = make_user(db, role="member")
    commission = Commission(
        id=uuid.uuid4(), name="Communication", status="active",
        created_at=datetime.utcnow(), updated_at=datetime.utcnow(),
    )
    db.add(commission)
    db.commit()
    applied = client.post(
        f"/api/v1/commissions/{commission.id}/apply",
        json={"reason": "Je souhaite rejoindre la commission."},
        headers=auth_headers(applicant),
    )
    assert applied.status_code == 200, applied.text
    # The EB rejects, with a reason.
    application = db.query(CommissionApplication).filter(
        CommissionApplication.id == applied.json()["data"]["id"]
    ).one()
    application.status = "rejected"
    application.reviewed_by_id = reviewer.id
    application.reviewed_at = datetime.utcnow()
    application.rejection_reason = REASON
    db.commit()
    return applicant, commission, application


def my_applications(client, user):
    response = client.get("/api/v1/commissions/me/applications", headers=auth_headers(user))
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_applicant_reads_the_reason_of_the_rejection(client, rejected):
    applicant, commission, application = rejected
    [mine] = my_applications(client, applicant)
    assert mine["id"] == str(application.id)
    assert mine["status"] == "rejected"
    # Serialized by alias (snake_case), as the v1 screen reads it.
    assert mine["rejection_reason"] == REASON
    assert mine["reviewed_at"]


def test_reason_is_never_shown_to_another_member(client, db, rejected):
    _, commission, _ = rejected
    other = make_user(db, role="member")
    assert my_applications(client, other) == []
    detail = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(other))
    assert detail.status_code == 200
    assert REASON not in detail.text


def test_applicant_can_apply_again_and_the_rejection_stays(client, db, rejected):
    applicant, commission, application = rejected
    again = client.post(
        f"/api/v1/commissions/{commission.id}/apply",
        json={"reason": "Je candidate de nouveau, avec plus de disponibilités."},
        headers=auth_headers(applicant),
    )
    assert again.status_code == 200, again.text

    mine = my_applications(client, applicant)
    assert [a["status"] for a in mine] == ["pending", "rejected"]  # newest first
    db.expire_all()
    kept = db.query(CommissionApplication).filter(CommissionApplication.id == application.id).one()
    assert kept.status == "rejected" and kept.rejection_reason == REASON

    detail = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(applicant)).json()["data"]
    pending = detail.get("myPendingApplication") or detail.get("my_pending_application")
    assert pending and pending["id"] == again.json()["data"]["id"]
