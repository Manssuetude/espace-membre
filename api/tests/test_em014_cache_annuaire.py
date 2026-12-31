"""EM-014: the list the members read has no cache.

The Espace Bureau suspends a member by writing public.users.status (EB-022). Right after,
the member must be absent from the directory, without waiting for a cache to expire.
"""
import pytest

from app.core.cache import list_cache
from app.models.user import User
from tests.conftest import auth_headers, make_user


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def listed_ids(client, viewer):
    response = client.get("/api/v1/users", params={"limit": 100}, headers=auth_headers(viewer))
    assert response.status_code == 200, response.text
    return {member["id"] for member in response.json()["data"]["data"]}


def test_member_suspended_right_after_a_read_is_absent_from_the_next_one(client, db):
    viewer = make_user(db)
    member = make_user(db)
    assert str(member.id) in listed_ids(client, viewer)

    # The EB suspends the member, straight after the read (no cache cleared here).
    db.query(User).filter(User.id == member.id).update({"status": "suspended"})
    db.commit()

    assert str(member.id) not in listed_ids(client, viewer)


def test_member_list_is_never_stored_in_the_cache(client, db):
    viewer = make_user(db)
    make_user(db)
    listed_ids(client, viewer)
    assert not [key for key in list_cache.cache.keys() if "member_only:True" in str(key)]
