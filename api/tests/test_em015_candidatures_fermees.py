"""EM-015: an application is refused when the Espace Bureau closed the applications.

public.commissions.applications_open is written by the EB (EB-010). The EM reads it: the
detail and the list carry applicationsOpen, and POST /apply is refused server side.
"""
import uuid
from datetime import datetime

import pytest

from app.core.cache import list_cache
from app.models.commission import Commission, CommissionApplication
from tests.conftest import auth_headers, make_user

REASON = {"reason": "Je souhaite rejoindre la commission."}


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def make_commission(db, applications_open):
    commission = Commission(
        id=uuid.uuid4(),
        name=f"Commission {uuid.uuid4().hex[:8]}",
        status="active",
        applications_open=applications_open,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(commission)
    db.commit()
    return commission


def applications_of(db, commission, user):
    return db.query(CommissionApplication).filter(
        CommissionApplication.commission_id == commission.id,
        CommissionApplication.user_id == user.id,
    ).count()


def test_closed_commission_refuses_an_application(client, db):
    member = make_user(db, role="member")
    commission = make_commission(db, applications_open=False)

    response = client.post(
        f"/api/v1/commissions/{commission.id}/apply", json=REASON, headers=auth_headers(member)
    )

    assert response.status_code == 400, response.text
    assert "fermées" in response.json()["detail"]
    assert applications_of(db, commission, member) == 0


def test_open_commission_still_accepts_an_application(client, db):
    member = make_user(db, role="member")
    commission = make_commission(db, applications_open=True)

    response = client.post(
        f"/api/v1/commissions/{commission.id}/apply", json=REASON, headers=auth_headers(member)
    )

    assert response.status_code == 200, response.text
    assert applications_of(db, commission, member) == 1


def test_closing_in_the_eb_takes_effect_at_once(client, db):
    """The refusal reads the row, not a cache: closing then applying is refused."""
    member = make_user(db, role="member")
    commission = make_commission(db, applications_open=True)
    client.get("/api/v1/commissions", headers=auth_headers(member))  # warm the list cache

    commission.applications_open = False  # what the EB writes
    db.commit()

    response = client.post(
        f"/api/v1/commissions/{commission.id}/apply", json=REASON, headers=auth_headers(member)
    )
    assert response.status_code == 400, response.text


@pytest.mark.parametrize("applications_open", [True, False])
def test_detail_and_list_say_whether_applications_are_open(client, db, applications_open):
    member = make_user(db, role="member")
    commission = make_commission(db, applications_open=applications_open)

    detail = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(member))
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["applications_open"] is applications_open  # detail: by_alias

    listed = client.get("/api/v1/commissions", headers=auth_headers(member)).json()["data"]
    items = listed["data"]  # paginated: {data, total, page, limit, totalPages}
    mine = [c for c in items if c["id"] == str(commission.id)]
    assert mine and mine[0]["applicationsOpen"] is applications_open
