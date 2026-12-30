"""EM-013: the member's profile is written to public.users as the EB reads it.

The EB reads public.users directly (fiche membre) and its journal through
bureau.audit_log: the checks below read the row with plain SQL, outside the API.
"""
from sqlalchemy import text

from tests.conftest import auth_headers, make_user, test_engine
from tests.test_em084_audit_author import audit_log  # noqa: F401 (fixture)


def row_of(user):
    """The row of public.users, read as the EB reads it."""
    with test_engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT first_name, last_name, email, role, status, phone, address, postal_code, city, bio,"
                " avatar_url, directory_visibility, updated_at FROM public.users WHERE id = :id"
            ),
            {"id": user.id},
        ).mappings().one()


PROFILE = {
    "firstName": "  Toto ",
    "lastName": "Exemple",
    "email": "",
    "phone": "06 00 00 00 00",
    "address": "1 rue de l'Exemple",
    "postalCode": "75000",
    "city": "Paris",
    "country": "France",
    "bio": "Lecteur de Montaigne",
}


def test_profile_change_is_read_in_the_database(client, db):
    member = make_user(db, role="member")
    before = row_of(member)

    response = client.patch("/api/v1/users/me", json=PROFILE, headers=auth_headers(member))
    assert response.status_code == 200, response.text
    assert response.json()["data"]["bio"] == "Lecteur de Montaigne"

    row = row_of(member)
    assert row["first_name"] == "Toto"  # trimmed
    assert (row["phone"], row["address"], row["postal_code"], row["city"], row["bio"]) == (
        "06 00 00 00 00",
        "1 rue de l'Exemple",
        "75000",
        "Paris",
        "Lecteur de Montaigne",
    )
    assert row["email"] == before["email"]  # never changed from the profile
    assert row["directory_visibility"] == before["directory_visibility"]
    assert row["updated_at"] != before["updated_at"]


def test_emptied_field_is_stored_as_null(client, db):
    member = make_user(db, role="member")
    client.patch("/api/v1/users/me", json={"city": "Lyon", "phone": "0600000000"}, headers=auth_headers(member))

    response = client.patch("/api/v1/users/me", json={"city": "", "phone": "   "}, headers=auth_headers(member))
    assert response.status_code == 200, response.text
    row = row_of(member)
    assert row["city"] is None and row["phone"] is None


def test_only_the_keys_sent_change(client, db):
    member = make_user(db, role="member")
    client.patch("/api/v1/users/me", json={"city": "Lyon", "bio": "Avant"}, headers=auth_headers(member))

    client.patch("/api/v1/users/me", json={"bio": "Après"}, headers=auth_headers(member))
    row = row_of(member)
    assert (row["city"], row["bio"]) == ("Lyon", "Après")


def test_role_status_and_mail_cannot_be_changed(client, db):
    member = make_user(db, role="member")
    before = row_of(member)

    response = client.patch(
        "/api/v1/users/me",
        json={"role": "super_admin", "status": "suspended", "email": "autre@example.com", "bio": "Bonjour"},
        headers=auth_headers(member),
    )
    assert response.status_code == 200, response.text
    row = row_of(member)
    assert (row["role"], row["status"], row["email"]) == (before["role"], before["status"], before["email"])
    assert row["bio"] == "Bonjour"


def test_empty_name_and_too_long_values_are_refused(client, db):
    member = make_user(db, role="member")
    before = row_of(member)

    for body in ({"firstName": "  "}, {"lastName": None}, {"postalCode": "1" * 21}, {"city": "x" * 101}):
        response = client.patch("/api/v1/users/me", json=body, headers=auth_headers(member))
        assert response.status_code == 422, (body, response.status_code)
    row = row_of(member)
    assert (row["first_name"], row["last_name"]) == (before["first_name"], before["last_name"])


def test_profile_change_reaches_the_journal_with_its_reason(client, db, audit_log):  # noqa: F811
    member = make_user(db, role="member")

    response = client.patch("/api/v1/users/me", json={"city": "Lille"}, headers=auth_headers(member))
    assert response.status_code == 200, response.text

    updates = [r for r in audit_log(row_id=str(member.id)) if r.action == "update"]
    assert updates
    assert {(r.actor_user_id, r.app, r.reason) for r in updates} == {
        (member.id, "em", "Modification du profil par le membre")
    }
