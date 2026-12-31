"""EM-014: the directory, with the member's own choice of what it shows.

The rules on what the list returns are in test_em009_public_profiles.py. Here: the
member sets their visibility through the API (two levels per field, hidden by
default), cannot leave the directory, and the list follows the choice.
"""
import json

import pytest
from sqlalchemy import text

from app.core.cache import list_cache
from app.schemas.user import DIRECTORY_VISIBILITY_KEYS
from tests.conftest import auth_headers, make_user, test_engine
from tests.test_em009_public_profiles import HIDDEN_BY_DEFAULT, NEVER, make_secret_member, members_of
from tests.test_em084_audit_author import audit_log  # noqa: F401 (fixture)

URL = "/api/v1/users/me/directory-visibility"


@pytest.fixture(autouse=True)
def _empty_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def stored_visibility(user):
    with test_engine.connect() as connection:
        return connection.execute(
            text("SELECT directory_visibility FROM public.users WHERE id = :id"), {"id": user.id}
        ).scalar_one()


def test_fields_are_hidden_by_default(client, db):
    toto, viewer = make_secret_member(db), make_user(db)
    entry = members_of(client, viewer)[str(toto.id)]
    for key in ("phone", "personalEmail", "city", "birthDate", "jobTitle", "links", "cvUrl"):
        assert entry[key] is None, key
    assert entry["bio"] == "Bio de Toto"  # always on the card


def test_a_field_appears_only_after_its_owner_made_it_visible(client, db):
    toto, viewer = make_secret_member(db), make_user(db)

    response = client.patch(URL, json={"phone": True, "city": True}, headers=auth_headers(toto))
    assert response.status_code == 200, response.text
    assert stored_visibility(toto) == {key: key in ("phone", "city") for key in DIRECTORY_VISIBILITY_KEYS}

    list_cache.clear()
    entry = members_of(client, viewer)[str(toto.id)]
    assert entry["phone"] == HIDDEN_BY_DEFAULT["phone"] and entry["city"] == HIDDEN_BY_DEFAULT["city"]
    assert entry["personalEmail"] is None and entry["jobTitle"] is None

    # Hidden again.
    client.patch(URL, json={"phone": False}, headers=auth_headers(toto))
    list_cache.clear()
    entry = members_of(client, viewer)[str(toto.id)]
    assert entry["phone"] is None and entry["city"] == HIDDEN_BY_DEFAULT["city"]


def test_keys_not_sent_keep_their_value(client, db):
    toto = make_secret_member(db, visible=("job_title",))
    client.patch(URL, json={"links": True}, headers=auth_headers(toto))
    visibility = stored_visibility(toto)
    assert visibility["job_title"] is True and visibility["links"] is True and visibility["phone"] is False


@pytest.mark.parametrize(
    "body",
    [
        {"listed": False},  # no way to leave the directory
        {"hidden": True},
        {"address": True},  # never visible to members
        {"postal_code": True},
        {"emergency_contact": True},
        {"email": True},
        {"phone": "yes"},  # two levels only: true or false
        {"phone": 1},
    ],
)
def test_other_keys_and_values_are_refused(client, db, body):
    toto = make_secret_member(db)
    before = stored_visibility(toto)
    response = client.patch(URL, json=body, headers=auth_headers(toto))
    assert response.status_code == 422, response.text
    assert stored_visibility(toto) == before


def test_a_member_stays_listed_whatever_they_hide(client, db):
    toto, viewer = make_secret_member(db), make_user(db)
    client.patch(URL, json={key: False for key in DIRECTORY_VISIBILITY_KEYS}, headers=auth_headers(toto))
    list_cache.clear()
    assert str(toto.id) in members_of(client, viewer)


def test_address_postal_code_and_emergency_contact_never_appear(client, db):
    toto, viewer = make_secret_member(db), make_user(db)
    client.patch(URL, json={key: True for key in DIRECTORY_VISIBILITY_KEYS}, headers=auth_headers(toto))
    list_cache.clear()
    entry = json.dumps(members_of(client, viewer)[str(toto.id)])
    for label, value in NEVER.items():
        assert value not in entry, label


def test_guests_and_suspended_members_never_appear(client, db):
    viewer = make_user(db)
    guest = make_user(db, role="guest")
    suspended = make_user(db, status="suspended")
    listed = members_of(client, viewer, limit=100)
    assert str(guest.id) not in listed and str(suspended.id) not in listed


def test_a_guest_cannot_set_a_visibility(client, db):
    guest = make_user(db, role="guest")
    assert client.patch(URL, json={"phone": True}, headers=auth_headers(guest)).status_code in (401, 403)


def test_the_choice_reaches_the_journal(client, db, audit_log):  # noqa: F811
    toto = make_user(db)
    assert client.patch(URL, json={"city": True}, headers=auth_headers(toto)).status_code == 200
    updates = [r for r in audit_log(row_id=str(toto.id)) if r.action == "update"]
    assert {(r.actor_user_id, r.reason) for r in updates} == {
        (toto.id, "Visibilité dans l'annuaire modifiée par le membre")
    }
