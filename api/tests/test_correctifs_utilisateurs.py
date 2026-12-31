"""The users list has a fixed order (the creation of a member left the EM with EM-026)."""
from tests.conftest import auth_headers, make_user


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
