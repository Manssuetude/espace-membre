"""EM-043 / EM-044 (API) / EM-046 (counter): the Integration commission validates or refuses guests
and sees how many of their 3 invited séances they used; the Secretariat and the Integration
commission can suspend, reactivate or remove a member. Everything is traced."""
import uuid
from datetime import date, time, timedelta

import pytest

from app.models.audit_log import AuditLog
from app.models.commission import Commission, CommissionMember
from app.models.guest_decision import GuestDecision
from app.models.invitation_request import InvitationRequest
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.user import User
from tests.conftest import auth_headers, make_user

GUESTS = "/api/v1/integration/guests"


def make_session(db, days_ago=0, title=None, status="completed"):
    session = SessionModel(
        id=uuid.uuid4(),
        title=title or f"Séance J-{days_ago}",
        type="workshop",
        date=date.today() - timedelta(days=days_ago),
        start_time=time(19, 0),
        end_time=time(21, 0),
        max_participants=30,
        registered=0,
        status=status,
    )
    db.add(session)
    db.commit()
    return session


def make_guest(db, *sessions, attended=()):
    guest = make_user(db, role="guest")
    for session in sessions:
        db.add(SessionRegistration(session_id=session.id, user_id=guest.id, attended=session.id in attended))
        session.registered += 1
    db.commit()
    return guest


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


@pytest.fixture
def integration(db):
    return in_commission(db, "Intégration", make_user(db))


@pytest.fixture
def secretariat(db):
    return in_commission(db, "Secrétariat", make_user(db))


@pytest.fixture
def admin(db):
    return make_user(db, role="admin")


def rows(response):
    return response.json()["data"]


# --- who can see and decide -----------------------------------------------------------------------------


def test_integration_commission_and_admins_can_list_guests(client, db, integration, admin):
    assert client.get(GUESTS, headers=auth_headers(integration)).status_code == 200
    assert client.get(GUESTS, headers=auth_headers(admin)).status_code == 200


def test_secretariat_and_plain_members_cannot_list_or_decide(client, db, secretariat):
    guest = make_guest(db, make_session(db))
    plain = make_user(db)

    for person in (secretariat, plain):
        assert client.get(GUESTS, headers=auth_headers(person)).status_code == 403
        assert client.post(f"{GUESTS}/{guest.id}/validate", headers=auth_headers(person)).status_code == 403
        assert client.post(f"{GUESTS}/{guest.id}/refuse", json={}, headers=auth_headers(person)).status_code == 403
    db.refresh(guest)
    assert guest.role == "guest"


# --- the list: sessions, counter, mini profile -------------------------------------------------------------


def test_only_active_guests_are_listed(client, db, integration):
    guest = make_guest(db, make_session(db))
    make_user(db)  # a member
    make_user(db, role="guest", status="suspended")

    result = rows(client.get(GUESTS, headers=auth_headers(integration)))

    assert [r["id"] for r in result] == [str(guest.id)]


def test_the_counter_counts_attended_séances_against_the_limit_of_three(client, db, integration):
    s1, s2, s3, s4 = (make_session(db, days_ago) for days_ago in (30, 20, 10, 0))
    guest = make_guest(db, s1, s2, s3, s4, attended={s1.id, s2.id})

    (row,) = rows(client.get(GUESTS, headers=auth_headers(integration)))

    assert row["id"] == str(guest.id)
    assert row["sessionsConsumed"] == 2
    assert row["sessionLimit"] == 3
    assert row["sessionsRemaining"] == 1
    assert row["atLimit"] is False
    assert len(row["sessions"]) == 4
    assert sorted(s["attended"] for s in row["sessions"]) == [False, False, True, True]


def test_the_limit_is_reached_at_three_attended_séances(client, db, integration):
    sessions = [make_session(db, d) for d in (30, 20, 10)]
    make_guest(db, *sessions, attended={s.id for s in sessions})

    (row,) = rows(client.get(GUESTS, headers=auth_headers(integration)))

    assert (row["sessionsConsumed"], row["sessionsRemaining"], row["atLimit"]) == (3, 0, True)


def test_the_list_can_be_narrowed_to_one_séance(client, db, integration):
    first, second = make_session(db, 7, "A"), make_session(db, 3, "B")
    in_first = make_guest(db, first)
    make_guest(db, second)

    result = rows(client.get(f"{GUESTS}?sessionId={first.id}", headers=auth_headers(integration)))

    assert [r["id"] for r in result] == [str(in_first.id)]


def test_the_mini_profile_comes_from_the_invitation_request(client, db, integration):
    session = make_session(db)
    guest = make_guest(db, session)
    sponsor = make_user(db)
    db.add(
        InvitationRequest(
            id=uuid.uuid4(), email=guest.email, full_name="Invitée", reason="Elle travaille sur le même sujet",
            session_id=session.id, requested_by=sponsor.id, status="approved",
        )
    )
    db.commit()

    (row,) = rows(client.get(GUESTS, headers=auth_headers(integration)))

    assert row["miniProfile"] == {
        "reason": "Elle travaille sur le même sujet",
        "requestedBy": f"{sponsor.first_name} {sponsor.last_name}",
    }


def test_a_guest_without_invitation_request_has_no_mini_profile(client, db, integration):
    make_guest(db, make_session(db))

    (row,) = rows(client.get(GUESTS, headers=auth_headers(integration)))

    assert row["miniProfile"] is None and row["decision"] is None


def test_the_list_carries_no_contact_details(client, db, integration):
    guest = make_guest(db, make_session(db))
    guest.phone, guest.address = "0611223344", "12 rue des Lilas"
    db.commit()

    response = client.get(GUESTS, headers=auth_headers(integration))

    assert "0611223344" not in response.text and "12 rue des Lilas" not in response.text


# --- validating -----------------------------------------------------------------------------------------------


def test_integration_validates_a_guest_who_becomes_a_member(client, db, integration):
    guest = make_guest(db, make_session(db))

    response = client.post(f"{GUESTS}/{guest.id}/validate", headers=auth_headers(integration))

    assert response.status_code == 200
    db.refresh(guest)
    assert guest.role == "member"
    decision = db.query(GuestDecision).one()
    assert (decision.user_id, decision.decision, decision.decided_by) == (guest.id, "validated", integration.id)
    assert decision.decided_at is not None


def test_validation_is_traced(client, db, integration):
    guest = make_guest(db, make_session(db))

    client.post(f"{GUESTS}/{guest.id}/validate", headers=auth_headers(integration))

    (entry,) = db.query(AuditLog).all()
    assert entry.action == "user.promoted_to_member"
    assert entry.actor_id == integration.id
    assert entry.target_id == str(guest.id)
    assert (entry.before, entry.after) == ({"role": "guest"}, {"role": "member"})


def test_admins_can_still_validate(client, db, admin):
    guest = make_guest(db, make_session(db))

    assert client.post(f"{GUESTS}/{guest.id}/validate", headers=auth_headers(admin)).status_code == 200


def test_the_older_admin_upgrade_route_records_the_decision_too(client, db, admin):
    guest = make_guest(db, make_session(db))

    client.post(f"/api/v1/users/{guest.id}/upgrade", headers=auth_headers(admin))

    assert db.query(GuestDecision).one().decision == "validated"


def test_validating_twice_or_a_member_is_a_conflict(client, db, integration):
    guest = make_guest(db, make_session(db))
    member = make_user(db)

    first = client.post(f"{GUESTS}/{guest.id}/validate", headers=auth_headers(integration))
    again = client.post(f"{GUESTS}/{guest.id}/validate", headers=auth_headers(integration))
    on_member = client.post(f"{GUESTS}/{member.id}/validate", headers=auth_headers(integration))

    assert first.status_code == 200
    assert again.status_code == 409 and on_member.status_code == 409
    assert db.query(GuestDecision).count() == 1


def test_unknown_guest_is_a_404(client, db, integration):
    assert client.post(f"{GUESTS}/{uuid.uuid4()}/validate", headers=auth_headers(integration)).status_code == 404
    assert client.post(f"{GUESTS}/{uuid.uuid4()}/refuse", json={}, headers=auth_headers(integration)).status_code == 404


# --- refusing --------------------------------------------------------------------------------------------------


def test_integration_refuses_a_guest_with_a_reason(client, db, integration):
    guest = make_guest(db, make_session(db))

    response = client.post(
        f"{GUESTS}/{guest.id}/refuse", json={"reason": "Ne partage pas les valeurs"}, headers=auth_headers(integration)
    )

    assert response.status_code == 200
    db.refresh(guest)
    assert guest.role == "guest"  # not promoted
    decision = db.query(GuestDecision).one()
    assert (decision.decision, decision.reason, decision.decided_by) == ("refused", "Ne partage pas les valeurs", integration.id)


def test_a_refusal_is_traced(client, db, integration):
    guest = make_guest(db, make_session(db))

    client.post(f"{GUESTS}/{guest.id}/refuse", json={}, headers=auth_headers(integration))

    (entry,) = db.query(AuditLog).all()
    assert entry.action == "guest.refused"
    assert entry.actor_id == integration.id and entry.target_id == str(guest.id)


def test_the_list_shows_the_decision_and_filters_by_it(client, db, integration):
    pending = make_guest(db, make_session(db))
    refused = make_guest(db, make_session(db))
    client.post(f"{GUESTS}/{refused.id}/refuse", json={"reason": "Non"}, headers=auth_headers(integration))

    everyone = {r["id"]: r for r in rows(client.get(GUESTS, headers=auth_headers(integration)))}
    only_pending = rows(client.get(f"{GUESTS}?decision=pending", headers=auth_headers(integration)))
    only_refused = rows(client.get(f"{GUESTS}?decision=refused", headers=auth_headers(integration)))

    assert everyone[str(refused.id)]["decision"]["decision"] == "refused"
    assert everyone[str(refused.id)]["decision"]["reason"] == "Non"
    assert everyone[str(refused.id)]["decision"]["decidedBy"] == f"{integration.first_name} {integration.last_name}"
    assert everyone[str(pending.id)]["decision"] is None
    assert [r["id"] for r in only_pending] == [str(pending.id)]
    assert [r["id"] for r in only_refused] == [str(refused.id)]


def test_refusing_a_member_or_an_unknown_decision_filter_is_rejected(client, db, integration):
    member = make_user(db)

    assert client.post(f"{GUESTS}/{member.id}/refuse", json={}, headers=auth_headers(integration)).status_code == 409
    assert client.get(f"{GUESTS}?decision=maybe", headers=auth_headers(integration)).status_code == 422


# --- suspending, reactivating and removing members ---------------------------------------------------------------


def act(client, person, member, action):
    return client.post(f"/api/v1/members/{member.id}/{action}", headers=auth_headers(person))


@pytest.mark.parametrize("who", ["secretariat", "integration", "admin"])
def test_secretariat_integration_and_admins_can_suspend_and_reactivate(client, db, who, secretariat, integration, admin):
    person = {"secretariat": secretariat, "integration": integration, "admin": admin}[who]
    member = make_user(db)

    assert act(client, person, member, "suspend").status_code == 200
    db.refresh(member)
    assert member.status == "suspended"
    assert act(client, person, member, "reactivate").status_code == 200
    db.refresh(member)
    assert member.status == "active"


def test_the_bureau_and_plain_members_cannot(client, db):
    bureau = in_commission(db, "Bureau", make_user(db))
    plain = make_user(db)
    member = make_user(db)

    for person in (bureau, plain):
        for action in ("suspend", "reactivate", "remove"):
            assert act(client, person, member, action).status_code == 403
    db.refresh(member)
    assert member.status == "active"


def test_commission_members_cannot_touch_an_admin(client, db, secretariat):
    boss = make_user(db, role="admin")

    for action in ("suspend", "remove"):
        assert act(client, secretariat, boss, action).status_code == 403
    db.refresh(boss)
    assert boss.status == "active"


def test_a_super_admin_can_suspend_an_admin(client, db):
    boss = make_user(db, role="admin")
    root = make_user(db, role="super_admin")

    assert act(client, root, boss, "suspend").status_code == 200


def test_suspension_and_reactivation_by_a_commission_are_traced(client, db, secretariat):
    member = make_user(db)

    act(client, secretariat, member, "suspend")
    act(client, secretariat, member, "reactivate")

    actions = [(e.action, e.actor_id) for e in db.query(AuditLog).order_by(AuditLog.created_at)]
    assert actions == [("user.suspended", secretariat.id), ("user.reactivated", secretariat.id)]


def test_removing_a_member_sets_the_left_status_and_locks_the_account(client, db, secretariat):
    member = make_user(db)
    token_headers = auth_headers(member)
    assert client.get("/api/v1/auth/me", headers=token_headers).status_code == 200

    response = act(client, secretariat, member, "remove")

    assert response.status_code == 200
    db.refresh(member)
    assert member.status == "left"
    assert client.get("/api/v1/auth/me", headers=token_headers).status_code == 401
    (entry,) = db.query(AuditLog).all()
    assert entry.action == "user.removed"
    assert (entry.before, entry.after) == ({"status": "active"}, {"status": "left"})
    assert entry.actor_id == secretariat.id


def test_a_suspended_member_can_be_removed_but_not_twice(client, db, secretariat):
    member = make_user(db, status="suspended")

    assert act(client, secretariat, member, "remove").status_code == 200
    assert act(client, secretariat, member, "remove").status_code == 409


def test_left_members_are_listed_under_their_own_status_and_never_as_active(client, db, secretariat, admin):
    gone = make_user(db)
    act(client, secretariat, gone, "remove")

    left = client.get("/api/v1/members?status=left", headers=auth_headers(admin)).json()["data"]
    active = client.get("/api/v1/members?status=active", headers=auth_headers(admin)).json()["data"]

    assert [r["id"] for r in left["data"]] == [str(gone.id)]
    assert str(gone.id) not in [r["id"] for r in active["data"]]
    assert left["stats"]["left"] == 1


def test_acting_on_an_unknown_member_is_a_404(client, db, secretariat):
    ghost = User(id=uuid.uuid4())

    for action in ("suspend", "reactivate", "remove"):
        assert act(client, secretariat, ghost, action).status_code == 404


def test_reactivating_someone_who_is_not_suspended_is_a_conflict(client, db, secretariat):
    assert act(client, secretariat, make_user(db), "reactivate").status_code == 409
