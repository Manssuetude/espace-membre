"""EM-061 / EM-062: an account is blocked until the required profile fields are filled and the
required forms (the image rights acknowledgement for now) are accepted. Not a banner: the API
refuses everything except what is needed to get out of that state."""
from datetime import date

import pytest

from app.core import required_forms
from app.core.config import settings
from app.core.required_forms import RequiredForm
from app.models.form_acceptance import FormAcceptance
from tests.conftest import auth_headers, make_user

PROFILE = {
    "phone": "0611223344",
    "dateOfBirth": "1990-05-17",
    "emergencyContactName": "Marie Durand",
    "emergencyContactPhone": "0699887766",
}


def blocked(client, user, path="/api/v1/sessions"):
    response = client.get(path, headers=auth_headers(user))
    return response


def fill_profile(client, user):
    assert client.patch("/api/v1/users/me", json=PROFILE, headers=auth_headers(user)).status_code == 200


def accept(client, user, key="image_rights"):
    return client.post(f"/api/v1/obligations/forms/{key}/accept", headers=auth_headers(user))


# --- the block ---------------------------------------------------------------------------------------------


def test_an_incomplete_account_is_refused_with_what_is_missing(client, db):
    member = make_user(db, complete=False)

    response = blocked(client, member)

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert detail["code"] == "OBLIGATIONS_PENDING"
    assert {"type": "profile", "fields": ["phone", "dateOfBirth", "emergencyContactName", "emergencyContactPhone"]} in detail["obligations"]
    assert any(o["type"] == "form" and o["key"] == "image_rights" for o in detail["obligations"])


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/v1/sessions"),
        ("GET", "/api/v1/directory"),
        ("GET", "/api/v1/themes"),
        ("GET", "/api/v1/dashboard/member"),
        ("POST", "/api/v1/attendance/scan"),
        ("GET", "/api/v1/resources"),
    ],
)
def test_every_area_is_closed_while_blocked(client, db, method, path):
    member = make_user(db, complete=False)

    response = client.request(method, path, headers=auth_headers(member), **({"json": {}} if method == "POST" else {}))

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "OBLIGATIONS_PENDING"


def test_the_way_out_stays_open(client, db):
    member = make_user(db, complete=False)
    headers = auth_headers(member)

    assert client.get("/api/v1/users/me", headers=headers).status_code == 200
    assert client.patch("/api/v1/users/me", json={"jobTitle": "x"}, headers=headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.get("/api/v1/obligations", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200


def test_other_users_data_stays_closed_even_on_the_user_routes(client, db):
    member = make_user(db, complete=False)
    other = make_user(db)

    assert client.get(f"/api/v1/users/{other.id}", headers=auth_headers(member)).status_code == 403
    assert client.get("/api/v1/users", headers=auth_headers(member)).status_code == 403


def test_admins_are_not_exempt(client, db):
    admin = make_user(db, role="admin", complete=False)

    assert client.get("/api/v1/members", headers=auth_headers(admin)).status_code == 403


def test_guests_are_not_concerned(client, db):
    from datetime import time
    import uuid

    from app.models.session import Session as SessionModel, SessionRegistration

    session = SessionModel(
        id=uuid.uuid4(), title="S", type="workshop", date=date.today(), start_time=time(19, 0), end_time=time(21, 0),
        max_participants=30, registered=1, status="upcoming",
    )
    db.add(session)
    db.commit()
    guest = make_user(db, role="guest", complete=False)
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    db.commit()

    assert client.get("/api/v1/sessions", headers=auth_headers(guest)).status_code == 200


# --- getting out of it -------------------------------------------------------------------------------------------


def test_filling_the_profile_alone_is_not_enough_while_a_form_is_pending(client, db):
    member = make_user(db, complete=False)

    fill_profile(client, member)

    response = blocked(client, member)
    assert response.status_code == 403
    assert [o["type"] for o in response.json()["detail"]["obligations"]] == ["form"]


def test_accepting_the_form_alone_is_not_enough_while_the_profile_is_empty(client, db):
    member = make_user(db, complete=False)

    assert accept(client, member).status_code == 200

    response = blocked(client, member)
    assert response.status_code == 403
    assert [o["type"] for o in response.json()["detail"]["obligations"]] == ["profile"]


def test_both_done_opens_the_account_at_once(client, db):
    member = make_user(db, complete=False)

    fill_profile(client, member)
    accept(client, member)

    assert blocked(client, member).status_code == 200


def test_acceptance_records_the_date_and_the_version_and_is_idempotent(client, db):
    member = make_user(db, complete=False)

    first, again = accept(client, member), accept(client, member)

    assert first.status_code == again.status_code == 200
    (row,) = db.query(FormAcceptance).filter_by(user_id=member.id).all()
    assert (row.form_key, row.version) == ("image_rights", required_forms.REQUIRED_FORMS[0].version)
    assert row.accepted_at is not None


def test_an_unknown_form_cannot_be_accepted(client, db):
    assert accept(client, make_user(db, complete=False), key="nope").status_code == 404


def test_obligations_endpoint_says_what_is_pending_and_the_form_text(client, db):
    member = make_user(db, complete=False)

    data = client.get("/api/v1/obligations", headers=auth_headers(member)).json()["data"]

    assert data["complete"] is False
    form = next(o for o in data["pending"] if o["type"] == "form")
    assert form["key"] == "image_rights" and form["label"] and len(form["text"]) > 40


def test_a_complete_account_has_nothing_pending(client, db):
    data = client.get("/api/v1/obligations", headers=auth_headers(make_user(db))).json()["data"]

    assert data == {"complete": True, "pending": []}


# --- the list of required forms is extensible ----------------------------------------------------------------------


def test_a_new_form_blocks_everyone_until_accepted(client, db, monkeypatch):
    member = make_user(db)
    assert blocked(client, member).status_code == 200
    extra = RequiredForm(key="charter", label="Charte", text="Je respecte la charte de l'association.", version=1)
    monkeypatch.setattr(required_forms, "REQUIRED_FORMS", required_forms.REQUIRED_FORMS + [extra])

    assert blocked(client, member).status_code == 403
    assert accept(client, member, key="charter").status_code == 200
    assert blocked(client, member).status_code == 200


def test_a_new_version_of_a_form_asks_again(client, db, monkeypatch):
    member = make_user(db)
    form = required_forms.REQUIRED_FORMS[0]
    monkeypatch.setattr(
        required_forms, "REQUIRED_FORMS", [RequiredForm(key=form.key, label=form.label, text=form.text, version=form.version + 1)]
    )

    assert blocked(client, member).status_code == 403
    assert accept(client, member).status_code == 200
    assert blocked(client, member).status_code == 200
    assert db.query(FormAcceptance).filter_by(user_id=member.id).count() == 2  # the old acceptance is kept as history


def test_the_gate_can_be_switched_off(client, db, monkeypatch):
    monkeypatch.setattr(settings, "OBLIGATIONS_GATE_ENABLED", False)

    assert blocked(client, make_user(db, complete=False)).status_code == 200
