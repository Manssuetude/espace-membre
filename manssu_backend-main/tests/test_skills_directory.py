"""EM-067 (API): members list what they can do; commission leaders and admins search for them."""
import uuid

import pytest

from app.models.commission import Commission
from tests.conftest import auth_headers, make_user

ME = "/api/v1/users/me"
SEARCH = "/api/v1/directory/skills"


def leader_of(db, name="Communication"):
    user = make_user(db)
    db.add(Commission(id=uuid.uuid4(), name=name, status="active", leader_id=user.id))
    db.commit()
    return user


def with_skills(db, skills, first="Alix", last="Martin", **extra):
    user = make_user(db)
    user.first_name, user.last_name = first, last
    user.skills = skills
    for key, value in extra.items():
        setattr(user, key, value)
    db.commit()
    return user


def search(client, viewer, term=""):
    return client.get(f"{SEARCH}?search={term}", headers=auth_headers(viewer))


def names(response):
    return [r["name"] for r in response.json()["data"]["data"]]


# --- entering skills -------------------------------------------------------------------------------------------


def test_a_member_lists_their_skills(client, db):
    member = make_user(db)

    response = client.patch(ME, json={"skills": ["Droit des associations", "Photographie"]}, headers=auth_headers(member))

    assert response.status_code == 200
    assert client.get(ME, headers=auth_headers(member)).json()["data"]["skills"] == ["Droit des associations", "Photographie"]


def test_skills_are_trimmed_deduplicated_and_blank_ones_dropped(client, db):
    member = make_user(db)

    client.patch(ME, json={"skills": ["  Droit ", "droit", "", "   ", "Photo"]}, headers=auth_headers(member))

    assert client.get(ME, headers=auth_headers(member)).json()["data"]["skills"] == ["Droit", "Photo"]


@pytest.mark.parametrize("skills", [["x" * 61], [f"skill {i}" for i in range(31)], "not a list", [123]])
def test_invalid_skills_are_rejected(client, db, skills):
    assert client.patch(ME, json={"skills": skills}, headers=auth_headers(make_user(db))).status_code == 422


def test_an_empty_list_clears_the_skills(client, db):
    member = with_skills(db, ["Droit"])

    client.patch(ME, json={"skills": []}, headers=auth_headers(member))

    assert client.get(ME, headers=auth_headers(member)).json()["data"]["skills"] == []


# --- searching -----------------------------------------------------------------------------------------------------


def test_a_commission_leader_finds_members_by_skill(client, db):
    leader = leader_of(db)
    with_skills(db, ["Droit des associations", "Photographie"], "Alix", "Martin")
    with_skills(db, ["Comptabilité"], "Bruno", "Durand")

    result = search(client, leader, "droit")

    assert result.status_code == 200
    assert names(result) == ["Alix Martin"]
    row = result.json()["data"]["data"][0]
    assert row["skills"] == ["Droit des associations", "Photographie"]
    assert row["matched"] == ["Droit des associations"]


def test_the_search_ignores_case_and_accents(client, db):
    leader = leader_of(db)
    with_skills(db, ["Comptabilité"], "Bruno", "Durand")

    assert names(search(client, leader, "COMPTABILITE")) == ["Bruno Durand"]
    assert names(search(client, leader, "comptabilité")) == ["Bruno Durand"]


def test_an_empty_search_lists_everybody_who_entered_skills(client, db):
    leader = leader_of(db)
    with_skills(db, ["Droit"], "Alix", "Martin")
    with_skills(db, [], "Bruno", "Durand")
    make_user(db)  # no skills at all

    assert names(search(client, leader)) == ["Alix Martin"]


def test_results_are_alphabetical_and_paginated(client, db):
    leader = leader_of(db)
    for first, last in [("Zoé", "Zola"), ("Alix", "Abel"), ("Bob", "Abel")]:
        with_skills(db, ["Droit"], first, last)

    full = search(client, leader, "droit").json()["data"]
    page = client.get(f"{SEARCH}?search=droit&limit=2&page=2", headers=auth_headers(leader)).json()["data"]

    assert [r["name"] for r in full["data"]] == ["Alix Abel", "Bob Abel", "Zoé Zola"]
    assert page["total"] == 3 and len(page["data"]) == 1 and page["totalPages"] == 2


def test_results_show_the_commissions_of_each_person(client, db):
    leader = leader_of(db)
    person = with_skills(db, ["Droit"])
    commission = Commission(id=uuid.uuid4(), name="Intégration", status="active", leader_id=person.id)
    db.add(commission)
    db.commit()

    row = search(client, leader, "droit").json()["data"]["data"][0]

    assert [c["name"] for c in row["commissions"]] == ["Intégration"]


# --- who can search -------------------------------------------------------------------------------------------------


def test_admins_can_search(client, db):
    with_skills(db, ["Droit"])

    assert search(client, make_user(db, role="admin"), "droit").status_code == 200


def test_plain_members_cannot_search(client, db):
    with_skills(db, ["Droit"])

    assert search(client, make_user(db), "droit").status_code == 403


def test_a_member_of_a_commission_who_is_not_its_leader_cannot_search(client, db):
    from app.models.commission import CommissionMember

    member = make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Communication", status="active")
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=member.id))
    db.commit()

    assert search(client, member, "droit").status_code == 403


def test_the_leader_of_an_archived_commission_cannot_search(client, db):
    former = make_user(db)
    db.add(Commission(id=uuid.uuid4(), name="Ancienne", status="archived", leader_id=former.id))
    db.commit()

    assert search(client, former, "droit").status_code == 403


def test_anonymous_cannot_search(client):
    assert client.get(SEARCH).status_code in (401, 403)


# --- who can be found -------------------------------------------------------------------------------------------------


def test_guests_suspended_left_and_deleted_accounts_are_not_found(client, db):
    leader = leader_of(db)
    with_skills(db, ["Droit"], role="guest")
    with_skills(db, ["Droit"], status="suspended")
    with_skills(db, ["Droit"], status="left")
    with_skills(db, ["Droit"], status="deleted")

    assert names(search(client, leader, "droit")) == []


def test_a_member_can_keep_their_skills_out_of_the_search(client, db):
    leader = leader_of(db)
    hidden = with_skills(db, ["Droit"], "Hidden", "Person")
    shown = with_skills(db, ["Droit"], "Shown", "Person")
    client.patch(ME, json={"fieldVisibility": {"skills": "private"}}, headers=auth_headers(hidden))

    assert names(search(client, leader, "droit")) == ["Shown Person"]
    assert shown is not None


def test_skills_follow_the_visibility_rules_on_the_directory_card(client, db):
    owner = with_skills(db, ["Droit"])
    viewer = make_user(db)

    card = client.get(f"/api/v1/directory/{owner.id}", headers=auth_headers(viewer)).json()["data"]
    assert card["skills"] == ["Droit"]

    client.patch(ME, json={"fieldVisibility": {"skills": "private"}}, headers=auth_headers(owner))
    card = client.get(f"/api/v1/directory/{owner.id}", headers=auth_headers(viewer)).json()["data"]
    assert "skills" not in card


def test_the_search_carries_no_contact_details(client, db):
    leader = leader_of(db)
    with_skills(db, ["Droit"], phone="0611223344", address="12 rue des Lilas")

    text = search(client, leader, "droit").text

    assert "0611223344" not in text and "12 rue des Lilas" not in text
