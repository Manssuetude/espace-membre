"""POST /users with an e-mail already taken is a 409; the users list has a fixed order."""
from app.models.user import User
from app.services.user_service import EMAIL_TAKEN
from tests.conftest import auth_headers, make_user


def test_an_email_already_taken_is_a_409_and_creates_nothing(client, db):
    admin = make_user(db, role="admin")
    body = {"email": "doublon@example.com", "firstName": "Toto", "lastName": "Exemple", "role": "member"}
    assert client.post("/api/v1/users", json=body, headers=auth_headers(admin)).status_code == 200
    second = client.post("/api/v1/users", json={**body, "firstName": "Titi"}, headers=auth_headers(admin))
    assert second.status_code == 409
    assert second.json() == {"detail": EMAIL_TAKEN}
    assert db.query(User).filter(User.email == "doublon@example.com").count() == 1


def test_the_users_list_is_ordered_by_last_name_first_name_then_id(client, db):
    names = [("Zoé", "Martin"), ("Anne", "Martin"), ("Paul", "Bernard"), ("Anne", "Martin"), ("Léa", "Durand")]
    created = []
    for first, last in names:
        user = make_user(db)
        user.first_name, user.last_name = first, last
        created.append(user)
    db.commit()
    ids = {str(u.id) for u in created}
    viewer = make_user(db)
    expected = sorted(created, key=lambda u: (u.last_name, u.first_name, str(u.id)))
    for page_size in (2, 100):
        listed = []
        for page in range(1, 50):
            data = client.get(f"/api/v1/users?page={page}&limit={page_size}", headers=auth_headers(viewer)).json()["data"]
            listed += [row["id"] for row in data["data"] if row["id"] in ids]
            if page >= data["totalPages"]:
                break
        assert listed == [str(u.id) for u in expected]
