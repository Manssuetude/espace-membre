"""An address already stored never makes a response fail: the address is validated on
input only. Reserved domains (@example.test) and masked addresses ("t***@...") of the
dev database used to give a 500 on the member list."""
import pytest

from tests.conftest import auth_headers, make_user


ADDRESSES = ["toto@example.test", "t***@example.com", "t***@example.test"]


@pytest.mark.parametrize("role", ["member", "admin"])
@pytest.mark.parametrize("email", ADDRESSES)
def test_the_member_list_answers_with_such_an_address(client, db, email, role):
    viewer = make_user(db, role=role)
    make_user(db, email=email)
    response = client.get("/api/v1/users", headers=auth_headers(viewer))
    assert response.status_code == 200


@pytest.mark.parametrize("email", ADDRESSES)
def test_the_own_profile_answers_with_such_an_address(client, db, email):
    member = make_user(db, email=email)
    response = client.get("/api/v1/users/me", headers=auth_headers(member))
    assert response.status_code == 200
    assert response.json()["data"]["email"] == email
