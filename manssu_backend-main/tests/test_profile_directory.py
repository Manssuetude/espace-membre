"""EM-060 / EM-064..067 (API): the extended profile, visibility chosen field by field, and the
directory cards built from it."""
import uuid
from datetime import date

import pytest

from app.models.commission import Commission, CommissionMember
from app.models.user_award import UserAwardWin
from tests.conftest import auth_headers, make_user

ME = "/api/v1/users/me"
DIRECTORY = "/api/v1/directory"

PROFILE = {
    "phone": "0611223344",
    "dateOfBirth": "1990-05-17",
    "emergencyContactName": "Marie Durand",
    "emergencyContactPhone": "0699887766",
    "jobTitle": "Architecte",
    "socialLinks": [
        {"type": "linkedin", "url": "https://linkedin.com/in/camille"},
        {"type": "website", "url": "https://camille.example.com"},
    ],
}


def patch_me(client, user, **body):
    return client.patch(ME, json=body, headers=auth_headers(user))


def filled(db, **overrides):
    """A member whose whole extended profile is filled."""
    user = make_user(db)
    user.phone = PROFILE["phone"]
    user.date_of_birth = date(1990, 5, 17)
    user.emergency_contact_name = PROFILE["emergencyContactName"]
    user.emergency_contact_phone = PROFILE["emergencyContactPhone"]
    user.job_title = PROFILE["jobTitle"]
    user.social_links = PROFILE["socialLinks"]
    for key, value in overrides.items():
        setattr(user, key, value)
    db.commit()
    return user


def in_commission(db, name, user, leader=False):
    commission = db.query(Commission).filter_by(name=name).first()
    if commission is None:
        commission = Commission(id=uuid.uuid4(), name=name, status="active")
        db.add(commission)
        db.commit()
    if leader:
        commission.leader_id = user.id
    else:
        db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=user.id))
    db.commit()
    return user


def card_of(client, viewer, owner):
    response = client.get(f"{DIRECTORY}/{owner.id}", headers=auth_headers(viewer))
    assert response.status_code == 200, response.text
    return response.json()["data"]


# --- own profile ---------------------------------------------------------------------------------------------


def test_a_new_profile_lists_what_is_still_missing(client, db):
    member = make_user(db, complete=False)

    data = client.get(ME, headers=auth_headers(member)).json()["data"]

    assert data["profileComplete"] is False
    assert data["missingFields"] == ["phone", "dateOfBirth", "emergencyContactName", "emergencyContactPhone"]


def test_filling_the_profile_completes_it(client, db):
    member = make_user(db, complete=False)

    response = patch_me(client, member, **PROFILE)

    assert response.status_code == 200, response.text
    data = client.get(ME, headers=auth_headers(member)).json()["data"]
    assert data["profileComplete"] is True and data["missingFields"] == []
    assert data["dateOfBirth"] == "1990-05-17"
    assert data["emergencyContactName"] == "Marie Durand"
    assert data["jobTitle"] == "Architecte"
    assert [link["type"] for link in data["socialLinks"]] == ["linkedin", "website"]


def test_a_blank_required_value_counts_as_missing(client, db):
    member = filled(db)

    patch_me(client, member, emergencyContactName="   ")

    data = client.get(ME, headers=auth_headers(member)).json()["data"]
    assert data["missingFields"] == ["emergencyContactName"]


@pytest.mark.parametrize(
    "body",
    [
        {"dateOfBirth": "2999-01-01"},
        {"dateOfBirth": "1800-01-01"},
        {"emergencyContactPhone": "12"},
        {"socialLinks": [{"type": "linkedin", "url": "http://insecure.example.com"}]},
        {"socialLinks": [{"type": "linkedin", "url": "javascript:alert(1)"}]},
        {"socialLinks": [{"type": "myspace", "url": "https://x.example.com"}]},
        {"socialLinks": [{"type": "other", "url": "https://x.example.com"}] * 9},
        {"fieldVisibility": {"address": "members"}},
        {"fieldVisibility": {"phone": "everyone"}},
    ],
)
def test_invalid_profile_values_are_rejected(client, db, body):
    assert patch_me(client, make_user(db), **body).status_code == 422


def test_changing_one_visibility_keeps_the_others(client, db):
    member = make_user(db)
    patch_me(client, member, fieldVisibility={"phone": "members"})

    patch_me(client, member, fieldVisibility={"email": "private"})

    visibility = client.get(ME, headers=auth_headers(member)).json()["data"]["fieldVisibility"]
    assert visibility["phone"] == "members" and visibility["email"] == "private"
    assert visibility["jobTitle"] == "members"  # untouched default


def test_defaults_keep_the_phone_private(client, db):
    visibility = client.get(ME, headers=auth_headers(make_user(db))).json()["data"]["fieldVisibility"]

    assert visibility == {
        "phone": "private", "email": "members", "dateOfBirth": "members", "jobTitle": "members", "socialLinks": "members",
        "skills": "members",
    }


def test_photo_and_video_refusals_are_saved(client, db):
    member = make_user(db)

    patch_me(client, member, photoRefused=True, videoRefused=False)

    data = client.get(ME, headers=auth_headers(member)).json()["data"]
    assert (data["photoRefused"], data["videoRefused"]) == (True, False)


def test_a_member_cannot_change_their_role_through_the_profile(client, db):
    member = make_user(db)

    patch_me(client, member, role="super_admin", status="active")

    assert client.get(ME, headers=auth_headers(member)).json()["data"]["role"] == "member"


def test_profile_changes_are_traced_by_field_name_only(client, db):
    from app.models.audit_log import AuditLog

    admin = make_user(db, role="admin")
    member = make_user(db)

    client.patch(
        f"/api/v1/users/{member.id}", json={"emergencyContactName": "Secret Name", "jobTitle": "Poète"},
        headers=auth_headers(admin),
    )

    (entry,) = db.query(AuditLog).all()
    assert sorted(entry.after["changedFields"]) == ["emergencyContactName", "jobTitle"]
    assert "Secret Name" not in str(entry.before) + str(entry.after)


def test_the_members_list_never_carries_the_extended_profile(client, db):
    filled(db)
    admin = make_user(db, role="admin")

    text = client.get("/api/v1/users?limit=100", headers=auth_headers(admin)).text

    assert "Marie Durand" not in text and "0699887766" not in text and "1990-05-17" not in text


# --- directory: who is in it -------------------------------------------------------------------------------------


def test_guests_suspended_and_left_members_are_not_in_the_directory(client, db):
    viewer = make_user(db)
    visible = make_user(db)
    make_user(db, role="guest")
    make_user(db, status="suspended")
    make_user(db, status="left")

    rows = client.get(DIRECTORY, headers=auth_headers(viewer)).json()["data"]["data"]

    assert {r["id"] for r in rows} == {str(viewer.id), str(visible.id)}


def test_admins_are_listed_like_members(client, db):
    admin = make_user(db, role="admin")

    rows = client.get(DIRECTORY, headers=auth_headers(make_user(db))).json()["data"]["data"]

    assert str(admin.id) in {r["id"] for r in rows}


def test_guests_cannot_read_the_directory(client, db):
    guest = make_user(db, role="guest")

    assert client.get(DIRECTORY, headers=auth_headers(guest)).status_code in (401, 403)


def test_a_guest_has_no_card(client, db):
    guest = make_user(db, role="guest")
    viewer = make_user(db)

    assert client.get(f"{DIRECTORY}/{guest.id}", headers=auth_headers(viewer)).status_code == 404
    assert client.get(f"{DIRECTORY}/{uuid.uuid4()}", headers=auth_headers(viewer)).status_code == 404


def test_the_list_is_alphabetical_searchable_and_paginated(client, db):
    viewer = make_user(db)
    for first, last, job in [("Zoé", "Zola", "Chef"), ("Alix", "Abel", "Notaire"), ("Bob", "Abel", "Chef")]:
        user = make_user(db)
        user.first_name, user.last_name, user.job_title = first, last, job
    db.commit()
    headers = auth_headers(viewer)

    names = lambda body: [r["name"] for r in body["data"]]  # noqa: E731
    everyone = client.get(f"{DIRECTORY}?limit=100", headers=headers).json()["data"]
    by_job = client.get(f"{DIRECTORY}?search=chef", headers=headers).json()["data"]
    page = client.get(f"{DIRECTORY}?limit=2&page=2", headers=headers).json()["data"]

    assert names(everyone).index("Alix Abel") < names(everyone).index("Bob Abel") < names(everyone).index("Zoé Zola")
    assert sorted(names(by_job)) == ["Bob Abel", "Zoé Zola"]
    assert page["total"] == 4 and len(page["data"]) == 2 and page["totalPages"] == 2


# --- directory: what the card shows --------------------------------------------------------------------------------


def test_a_member_sees_the_default_public_fields_and_not_the_private_ones(client, db):
    owner, viewer = filled(db), make_user(db)

    card = card_of(client, viewer, owner)

    assert card["email"] == owner.email and card["jobTitle"] == "Architecte"
    assert card["birthday"] == "05-17"
    assert [link["type"] for link in card["socialLinks"]] == ["linkedin", "website"]
    assert "phone" not in card  # private by default
    assert "emergencyContact" not in card
    assert "dateOfBirth" not in card and "1990" not in str(card)  # the year is never shown


def test_the_owner_chooses_what_to_open(client, db):
    owner, viewer = filled(db), make_user(db)
    patch_me(client, owner, fieldVisibility={"phone": "members", "jobTitle": "private", "email": "private"})

    card = card_of(client, viewer, owner)

    assert card["phone"] == PROFILE["phone"]
    assert "jobTitle" not in card and "email" not in card


def test_the_owner_sees_everything_on_their_own_card(client, db):
    owner = filled(db, field_visibility={"phone": "private", "jobTitle": "private"})

    card = card_of(client, owner, owner)

    assert card["phone"] == PROFILE["phone"] and card["jobTitle"] == "Architecte"
    assert card["emergencyContact"] == {"name": "Marie Durand", "phone": "0699887766"}


def test_admins_see_everything(client, db):
    owner = filled(db, field_visibility={"phone": "private", "email": "private"})
    admin = make_user(db, role="admin")

    card = card_of(client, admin, owner)

    assert card["phone"] and card["email"] and card["emergencyContact"]


def test_the_bureau_sees_its_audience_and_the_emergency_contact_but_not_private_fields(client, db):
    owner = filled(db, field_visibility={"phone": "bureau", "jobTitle": "private"})
    bureau = in_commission(db, "Bureau", make_user(db))
    plain = make_user(db)

    as_bureau, as_plain = card_of(client, bureau, owner), card_of(client, plain, owner)

    assert as_bureau["phone"] == PROFILE["phone"]
    assert as_bureau["emergencyContact"] == {"name": "Marie Durand", "phone": "0699887766"}
    assert "jobTitle" not in as_bureau  # private stays private, even for the Bureau
    assert "phone" not in as_plain and "emergencyContact" not in as_plain


def test_the_emergency_contact_never_reaches_ordinary_members_or_the_list(client, db):
    owner, viewer = filled(db), make_user(db)

    text = client.get(f"{DIRECTORY}?limit=100", headers=auth_headers(viewer)).text

    assert "Marie Durand" not in text and "0699887766" not in text


def test_the_list_applies_the_same_rules_as_the_single_card(client, db):
    owner = filled(db, field_visibility={"jobTitle": "private"})
    viewer = make_user(db)

    rows = client.get(f"{DIRECTORY}?limit=100", headers=auth_headers(viewer)).json()["data"]["data"]

    row = next(r for r in rows if r["id"] == str(owner.id))
    assert "jobTitle" not in row and row["email"] == owner.email


def test_the_card_shows_role_commissions_seniority_and_awards(client, db):
    owner, viewer = filled(db), make_user(db)
    in_commission(db, "Intégration", owner)
    in_commission(db, "Communication", owner, leader=True)
    db.add(UserAwardWin(id=uuid.uuid4(), user_id=owner.id, award_name="Meilleur débatteur", award_icon="🏆", year=2026))
    db.commit()

    card = card_of(client, viewer, owner)

    assert card["role"] == "member"
    assert {c["name"]: c["isLeader"] for c in card["commissions"]} == {"Intégration": False, "Communication": True}
    assert card["memberSince"]
    assert card["awards"] == [{"name": "Meilleur débatteur", "icon": "🏆", "year": 2026}]


def test_members_cannot_see_each_others_private_data_through_the_older_user_route(client, db):
    owner, viewer = filled(db), make_user(db)

    response = client.get(f"/api/v1/users/{owner.id}", headers=auth_headers(viewer))

    assert response.status_code == 403
