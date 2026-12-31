"""EM-071: the work groups of a session, made by the Activités commission in the EM.

A member of a commission that holds manage_session_plan draws the groups among the
registrants (a leader per group or none), then reworks them by hand. The registrants (guests
included while their access is open) see the groups; another member has neither the screen
nor the groups. Fictitious data only.
"""
import uuid
from datetime import timedelta

from app.models.session import SessionRegistration
from app.models.work_group import WorkGroup, WorkGroupMember
from tests.conftest import auth_headers, make_user
from tests.test_em021_ressources import make_publisher
from tests.test_em023_acces_invite import make_session, now_paris


def activites(db, **kwargs):
    return make_publisher(db, capability="manage_session_plan", name=f"Activités {uuid.uuid4().hex[:6]}", **kwargs)


def session_with(db, count, guest=None, status="upcoming"):
    session = make_session(db, now_paris() + timedelta(days=3), status=status)
    people = [make_user(db) for _ in range(count)]
    if guest is not None:
        people.append(guest)
    for person in people:
        db.add(SessionRegistration(session_id=session.id, user_id=person.id))
    db.commit()
    return session, people


def groups_url(session, rest=""):
    return f"/api/v1/sessions/{session.id}/groups{rest}"


def draw(client, user, session, number=2, leaders=False):
    return client.post(groups_url(session), json={"numberOfGroups": number, "withLeaders": leaders},
                       headers=auth_headers(user))


def test_activites_draws_the_groups_and_the_registrants_see_them(client, db):
    manager = activites(db)
    session, people = session_with(db, 6)
    response = draw(client, manager, session, number=3)
    assert response.status_code == 200, response.text
    groups = response.json()["data"]
    assert [g["name"] for g in groups] == ["Groupe A", "Groupe B", "Groupe C"]
    assert sorted(len(g["members"]) for g in groups) == [2, 2, 2]
    placed = {m["id"] for g in groups for m in g["members"]}
    assert placed == {str(p.id) for p in people}
    assert not any(m["isLeader"] for g in groups for m in g["members"])

    seen = client.get(groups_url(session), headers=auth_headers(people[0]))
    assert seen.status_code == 200
    assert seen.json()["data"] == groups


def test_a_leader_per_group_when_asked(client, db):
    manager = activites(db)
    session, _ = session_with(db, 5)
    groups = draw(client, manager, session, number=2, leaders=True).json()["data"]
    assert [sum(m["isLeader"] for m in g["members"]) for g in groups] == [1, 1]


def test_another_member_has_neither_the_screen_nor_the_groups(client, db):
    manager, other = activites(db), make_user(db)
    session, _ = session_with(db, 4)
    draw(client, manager, session)
    headers = auth_headers(other)
    assert client.get(groups_url(session, "/permissions"), headers=headers).json()["data"] == {"canManageGroups": False}
    assert client.get(groups_url(session, "/permissions"), headers=auth_headers(manager)).json()["data"] == {"canManageGroups": True}
    assert draw(client, other, session).status_code == 403
    assert client.get(groups_url(session, "/manage"), headers=headers).status_code == 403
    assert client.delete(groups_url(session), headers=headers).status_code == 403
    assert client.get(groups_url(session), headers=headers).status_code == 403


def test_a_revoked_capability_or_a_former_member_gives_no_right(client, db):
    session, _ = session_with(db, 4)
    assert draw(client, activites(db, revoked=True), session).status_code == 403
    assert draw(client, activites(db, left=True), session).status_code == 403


def test_a_new_draw_replaces_the_groups(client, db):
    manager = activites(db)
    session, _ = session_with(db, 4)
    draw(client, manager, session, number=2)
    groups = draw(client, manager, session, number=4).json()["data"]
    assert len(groups) == 4
    assert db.query(WorkGroup).filter(WorkGroup.session_id == session.id).count() == 4


def test_rework_by_hand_move_take_out_add_and_leader(client, db):
    manager = activites(db)
    session, people = session_with(db, 4)
    groups = draw(client, manager, session, number=2).json()["data"]
    a, b = groups
    mover = a["members"][0]["id"]
    headers = auth_headers(manager)

    moved = client.patch(groups_url(session, f"/members/{mover}"), json={"groupId": b["id"], "isLeader": True},
                         headers=headers).json()["data"]
    assert [m["id"] for m in moved[1]["members"]][0] == mover and moved[1]["members"][0]["isLeader"]

    out = client.patch(groups_url(session, f"/members/{mover}"), json={"groupId": None}, headers=headers)
    assert out.status_code == 200
    assert mover not in {m["id"] for g in out.json()["data"] for m in g["members"]}
    view = client.get(groups_url(session, "/manage"), headers=headers).json()["data"]
    assert {r["id"]: r["groupId"] for r in view["registrants"]}[mover] is None

    back = client.patch(groups_url(session, f"/members/{mover}"), json={"groupId": a["id"]}, headers=headers)
    assert mover in {m["id"] for m in back.json()["data"][0]["members"]}

    leader = client.patch(groups_url(session, f"/members/{mover}"), json={"isLeader": True}, headers=headers).json()["data"]
    assert any(m["id"] == mover and m["isLeader"] for m in leader[0]["members"])


def test_only_a_registrant_can_be_placed(client, db):
    manager, stranger = activites(db), make_user(db)
    session, _ = session_with(db, 2)
    group = draw(client, manager, session, number=1).json()["data"][0]
    response = client.patch(groups_url(session, f"/members/{stranger.id}"), json={"groupId": group["id"]},
                            headers=auth_headers(manager))
    assert response.status_code == 400
    assert db.query(WorkGroupMember).filter(WorkGroupMember.user_id == stranger.id).count() == 0


def test_refusals_of_the_draw(client, db):
    manager = activites(db)
    session, _ = session_with(db, 2)
    assert draw(client, manager, session, number=3).status_code == 400
    assert draw(client, manager, session, number=0).status_code == 422
    cancelled, _ = session_with(db, 4, status="cancelled")
    assert draw(client, manager, cancelled).status_code == 409
    assert client.post(f"/api/v1/sessions/{uuid.uuid4()}/groups", json={"numberOfGroups": 2},
                       headers=auth_headers(manager)).status_code == 404


def test_clear_deletes_every_group(client, db):
    manager = activites(db)
    session, _ = session_with(db, 4)
    draw(client, manager, session)
    assert client.delete(groups_url(session), headers=auth_headers(manager)).status_code == 200
    assert db.query(WorkGroup).filter(WorkGroup.session_id == session.id).count() == 0


def test_a_registered_guest_sees_the_groups_of_their_session_only(client, db):
    manager, guest = activites(db), make_user(db, role="guest")
    session, _ = session_with(db, 3, guest=guest)
    other, _ = session_with(db, 3)
    draw(client, manager, session)
    draw(client, manager, other)
    headers = auth_headers(guest)
    assert client.get(groups_url(session), headers=headers).status_code == 200
    assert client.get(groups_url(other), headers=headers).status_code == 403
    assert draw(client, guest, session).status_code == 403
    detail = client.get(f"/api/v1/sessions/{session.id}", headers=headers).json()["data"]
    assert len(detail["workGroups"]) == 2


def test_the_session_detail_hides_the_groups_from_a_member_not_registered(client, db):
    manager, other = activites(db), make_user(db)
    session, people = session_with(db, 4)
    draw(client, manager, session)
    assert client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(other)).json()["data"]["workGroups"] == []
    assert len(client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(people[0])).json()["data"]["workGroups"]) == 2
    assert len(client.get(f"/api/v1/sessions/{session.id}", headers=auth_headers(manager)).json()["data"]["workGroups"]) == 2


def test_a_second_draw_works_under_em_api(client, db):
    """Under em_api, a new draw deletes the previous groups: it needs c5e7a9b1d3f4."""
    manager = activites(db)
    session, _ = session_with(db, 4)
    assert draw(client, manager, session).status_code == 200
    assert draw(client, manager, session, number=4).status_code == 200
