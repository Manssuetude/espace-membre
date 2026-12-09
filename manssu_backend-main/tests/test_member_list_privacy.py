"""EM-008: the members list must not hand every member the phone and address of the others."""
from tests.conftest import auth_headers, make_user

PHONE = "0611223344"
ADDRESS = "12 rue des Lilas"


def make_contactable_member(db):
    user = make_user(db)
    user.phone = PHONE
    user.address = ADDRESS
    user.postal_code = "75011"
    user.city = "Paris"
    db.commit()
    return user


def listed(client, viewer):
    response = client.get("/api/v1/users?limit=100", headers=auth_headers(viewer))
    assert response.status_code == 200
    return response


def test_member_sees_no_contact_details_of_others(client, db):
    make_contactable_member(db)
    viewer = make_user(db)

    response = listed(client, viewer)

    assert PHONE not in response.text
    assert ADDRESS not in response.text
    assert "75011" not in response.text
    rows = response.json()["data"]["data"]
    assert all(row["phone"] is None and row["address"] is None for row in rows)


def test_member_still_gets_the_directory_fields(client, db):
    target = make_contactable_member(db)
    viewer = make_user(db)

    rows = listed(client, viewer).json()["data"]["data"]
    row = next(r for r in rows if r["id"] == str(target.id))

    assert row["email"] == target.email
    assert row["firstName"] == target.first_name
    assert row["role"] == "member"


def test_admin_keeps_the_contact_details(client, db):
    make_contactable_member(db)
    admin = make_user(db, role="admin")

    response = listed(client, admin)

    assert PHONE in response.text
    assert ADDRESS in response.text


def test_admin_listing_does_not_leak_to_members_through_the_cache(client, db):
    make_contactable_member(db)
    admin = make_user(db, role="admin")
    viewer = make_user(db)

    assert PHONE in listed(client, admin).text
    assert PHONE not in listed(client, viewer).text
    # And the other way round, once the member view is cached
    assert PHONE in listed(client, admin).text


def test_member_cannot_read_another_profile_directly(client, db):
    target = make_contactable_member(db)
    viewer = make_user(db)

    response = client.get(f"/api/v1/users/{target.id}", headers=auth_headers(viewer))

    assert response.status_code == 403
    assert PHONE not in response.text


def test_member_still_sees_own_contact_details(client, db):
    me = make_contactable_member(db)

    response = client.get("/api/v1/users/me", headers=auth_headers(me))

    assert response.status_code == 200
    assert response.json()["data"]["phone"] == PHONE
