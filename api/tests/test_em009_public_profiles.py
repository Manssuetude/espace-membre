"""EM-009: what a member may see of another member.

Fictitious data only (addresses @example.com, made-up phone numbers and streets).
"""
import json
import uuid
from datetime import date, datetime, timedelta

import pytest

from app.core.cache import list_cache
from app.models.commission import Commission, CommissionMember
from app.models.library import Book
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.theme import Theme
from app.models.work_group import WorkGroup, WorkGroupMember
from app.schemas.user import DIRECTORY_VISIBILITY_KEYS, MemberPublicProfile
from tests.conftest import auth_headers, make_user

# Values that a member must never read about another member.
NEVER = {
    "login e-mail": "toto.secret@example.com",
    "address": "12 rue Fictive",
    "postal code": "75999",
    "emergency contact": "Contact Urgence",
    "emergency phone": "0600000009",
}
# Values shown only if the owner made them visible (hidden here).
HIDDEN_BY_DEFAULT = {
    "phone": "0600000001",
    "personal e-mail": "toto.perso@example.com",
    "city": "Villefictive",
    "birth date": "1990-01-02",
    "job": "Metier Secret",
    "links": "https://example.com/toto-links",
    "cv": "cv/toto-cv.pdf",
}


@pytest.fixture(autouse=True)
def _empty_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def make_secret_member(db, visible=()):
    user = make_user(db, email=NEVER["login e-mail"])
    user.first_name, user.last_name = "Toto", "Secret"
    user.address, user.postal_code = NEVER["address"], NEVER["postal code"]
    user.emergency_contact = {"name": NEVER["emergency contact"], "phone": NEVER["emergency phone"]}
    user.phone, user.personal_email, user.city = HIDDEN_BY_DEFAULT["phone"], HIDDEN_BY_DEFAULT["personal e-mail"], HIDDEN_BY_DEFAULT["city"]
    user.birth_date = date(1990, 1, 2)
    user.job_title, user.cv_url = HIDDEN_BY_DEFAULT["job"], HIDDEN_BY_DEFAULT["cv"]
    user.links = [{"label": "LinkedIn", "url": HIDDEN_BY_DEFAULT["links"]}]
    user.bio = "Bio de Toto"
    user.directory_visibility = {key: key in visible for key in DIRECTORY_VISIBILITY_KEYS}
    db.commit()
    return user


def members_of(client, viewer, **params):
    response = client.get("/api/v1/users", params=params, headers=auth_headers(viewer))
    assert response.status_code == 200, response.text
    return {member["id"]: member for member in response.json()["data"]["data"]}


# ---------------------------------------------------------------- member list


def test_the_list_never_returns_address_postal_code_nor_emergency_contact(client, db):
    toto, viewer = make_secret_member(db), make_user(db)
    entry = members_of(client, viewer)[str(toto.id)]
    text = json.dumps(entry)
    for label, value in {**NEVER, **HIDDEN_BY_DEFAULT}.items():
        assert value not in text, label
    assert not {"email", "address", "postalCode", "emergencyContact", "status", "lastLogin"} & set(entry)


def test_the_list_follows_the_public_schema_and_always_shows_name_photo_bio_arrival_commissions(client, db):
    toto, viewer = make_secret_member(db), make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Commission Culture", status="active")
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=toto.id))
    left = Commission(id=uuid.uuid4(), name="Ancienne commission", status="active")
    db.add(left)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=left.id, user_id=toto.id, left_at=datetime.utcnow()))
    db.commit()

    entry = members_of(client, viewer)[str(toto.id)]
    assert set(entry) == set(MemberPublicProfile.model_fields)
    assert entry["name"] == "Toto Secret" and entry["bio"] == "Bio de Toto" and entry["memberSince"]
    assert entry["commissions"] == [{"id": str(commission.id), "name": "Commission Culture"}]


def test_a_phone_appears_only_if_its_owner_made_it_visible(client, db):
    viewer = make_user(db)
    hidden = make_secret_member(db)
    assert members_of(client, viewer)[str(hidden.id)]["phone"] is None

    hidden.directory_visibility = {**hidden.directory_visibility, "phone": True}
    db.commit()
    list_cache.clear()
    entry = members_of(client, viewer)[str(hidden.id)]
    assert entry["phone"] == HIDDEN_BY_DEFAULT["phone"]
    assert entry["city"] is None and entry["personalEmail"] is None  # the other keys stay hidden


def test_every_visible_key_shows_its_field(client, db):
    viewer = make_user(db)
    toto = make_secret_member(db, visible=DIRECTORY_VISIBILITY_KEYS)
    entry = members_of(client, viewer)[str(toto.id)]
    assert entry["phone"] == HIDDEN_BY_DEFAULT["phone"]
    assert entry["personalEmail"] == HIDDEN_BY_DEFAULT["personal e-mail"]
    assert entry["city"] == HIDDEN_BY_DEFAULT["city"]
    assert entry["birthDate"] == "1990-01-02"
    assert entry["jobTitle"] == HIDDEN_BY_DEFAULT["job"]
    assert entry["links"][0]["url"] == HIDDEN_BY_DEFAULT["links"]
    assert entry["cvUrl"] == HIDDEN_BY_DEFAULT["cv"]
    text = json.dumps(entry)
    for label, value in NEVER.items():  # even with everything visible
        assert value not in text, label


def test_guests_and_suspended_members_are_not_listed(client, db):
    viewer = make_user(db)
    guest = make_user(db, role="guest")
    suspended = make_user(db, status="suspended")
    member = make_user(db)
    listed = members_of(client, viewer)
    assert str(member.id) in listed
    assert str(guest.id) not in listed and str(suspended.id) not in listed
    for status in ("all", "suspended"):
        assert str(suspended.id) not in members_of(client, viewer, status=status)


def test_a_member_cannot_search_by_login_email(client, db):
    toto, viewer = make_secret_member(db), make_user(db)
    assert members_of(client, viewer, search="toto.secret@") == {}
    assert str(toto.id) in members_of(client, viewer, search="Secret")


def test_me_returns_everything_to_the_member_themself(client, db):
    toto = make_secret_member(db)
    me = client.get("/api/v1/users/me", headers=auth_headers(toto)).json()["data"]
    assert me["email"] == NEVER["login e-mail"]
    assert me["address"] == NEVER["address"] and me["postalCode"] == NEVER["postal code"]
    assert me["emergencyContact"] == {"name": NEVER["emergency contact"], "phone": NEVER["emergency phone"]}
    assert me["phone"] == HIDDEN_BY_DEFAULT["phone"] and me["city"] == HIDDEN_BY_DEFAULT["city"]
    assert me["personalEmail"] == HIDDEN_BY_DEFAULT["personal e-mail"] and me["birthDate"] == "1990-01-02"
    assert me["jobTitle"] == HIDDEN_BY_DEFAULT["job"] and me["cvUrl"] == HIDDEN_BY_DEFAULT["cv"]
    assert me["links"][0]["url"] == HIDDEN_BY_DEFAULT["links"]
    assert me["directoryVisibility"] == {key: False for key in DIRECTORY_VISIBILITY_KEYS}


def test_the_v1_admin_reads_the_public_profiles_too(client, db):
    """EM-026: the v1 admin list of the members left the EM; an admin reads the directory."""
    toto, admin = make_secret_member(db), make_user(db, role="admin")
    entry = members_of(client, admin)[str(toto.id)]
    assert "email" not in entry and "address" not in entry


# ---------------------------------------------------------------- every route that shows other members


@pytest.fixture
def world(db):
    """Toto Secret takes part in everything another member can read about."""
    toto, viewer = make_secret_member(db), make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Commission Toto", status="active", leader_id=toto.id)
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=toto.id, role="leader"))
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=viewer.id))
    start = datetime.utcnow() + timedelta(days=3)
    session = SessionModel(
        id=uuid.uuid4(), title="Séance", type="workshop", date=start.date(), start_time=start.time(),
        end_time=(start + timedelta(hours=2)).time(), max_participants=30, registered=1, status="upcoming",
    )
    db.add(session)
    db.commit()
    db.add(SessionRegistration(session_id=session.id, user_id=toto.id))
    db.add(SessionRegistration(session_id=session.id, user_id=viewer.id))  # EM-071: registrants see the groups
    group = WorkGroup(id=uuid.uuid4(), session_id=session.id, name="Groupe A", letter="A", color="primary")
    db.add(group)
    db.commit()
    db.add(WorkGroupMember(id=uuid.uuid4(), work_group_id=group.id, user_id=toto.id, is_leader=True))
    theme = Theme(id=uuid.uuid4(), title="Thème", description="Description", status="approved", submitted_by=toto.id)
    book = Book(id=uuid.uuid4(), owner_id=toto.id, title="Livre", author="Auteur")
    db.add_all([theme, book])
    db.commit()
    return {"toto": toto, "viewer": viewer, "commission": commission, "session": session, "theme": theme, "book": book}


MEMBER_ROUTES = [
    "/api/v1/users",
    "/api/v1/users?search=Toto",
    "/api/v1/commissions",
    "/api/v1/commissions/me",
    "/api/v1/commissions/{commission}",
    "/api/v1/sessions",
    "/api/v1/sessions/{session}",
    "/api/v1/sessions/{session}/groups",
    "/api/v1/themes",
    "/api/v1/themes/{theme}",
    "/api/v1/library/books",
    "/api/v1/library/books/{book}",
    "/api/v1/award-wins/user/{toto}",
    "/api/v1/awards/categories",
    "/api/v1/dashboard/member",
]


@pytest.mark.parametrize("route", MEMBER_ROUTES)
def test_no_route_shows_private_data_of_another_member(client, world, route):
    path = route.format(**{key: value.id for key, value in world.items()})
    response = client.get(path, headers=auth_headers(world["viewer"]))
    assert response.status_code == 200, f"{path}: {response.status_code} {response.text[:200]}"
    for label, value in {**NEVER, **HIDDEN_BY_DEFAULT}.items():
        assert value not in response.text, f"{label} in {path}"


@pytest.mark.parametrize("route", ["/api/v1/users", "/api/v1/commissions/{commission}", "/api/v1/sessions/{session}/groups"])
def test_the_walk_really_meets_toto(client, world, route):
    """Sanity check of the walk above: Toto is in these answers, by name only."""
    path = route.format(**{key: value.id for key, value in world.items()})
    assert "Secret" in client.get(path, headers=auth_headers(world["viewer"])).text


def test_work_groups_need_a_login(client, world):
    response = client.get(f"/api/v1/sessions/{world['session'].id}/groups")
    assert response.status_code in (401, 403)
