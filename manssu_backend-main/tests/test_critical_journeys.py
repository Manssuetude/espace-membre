"""EM-110: the critical journeys, each told start to finish through the real HTTP entry points (no direct
service call): login, QR presence, guest to member, blocked profile."""
import uuid
from datetime import date, timedelta

import pytest

from app.models.attendance import Attendance
from app.models.commission import Commission, CommissionMember
from app.models.session_invite import SessionInvite
from app.models.user import User
from app.services import auth_service as auth_service_module
from tests.conftest import auth_headers, make_user

PROFILE = {
    "phone": "0611223344",
    "dateOfBirth": "1990-05-17",
    "emergencyContactName": "Marie Durand",
    "emergencyContactPhone": "0699887766",
}


@pytest.fixture
def otp_codes(monkeypatch):
    """Every login code the app generates, in order: what the person would read in their mail."""
    codes: list[str] = []
    real = auth_service_module.generate_otp

    def recording(*args, **kwargs):
        code = real(*args, **kwargs)
        codes.append(code)
        return code

    monkeypatch.setattr(auth_service_module, "generate_otp", recording)
    return codes


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def login(client, email, codes):
    assert client.post("/api/v1/auth/send-otp", json={"email": email}).status_code == 200
    response = client.post("/api/v1/auth/verify-otp", json={"email": email, "otp": codes[-1]})
    assert response.status_code == 200, response.text
    return response.json()["data"]["accessToken"]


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


# --- 1. login ------------------------------------------------------------------------------------------------------


def test_journey_login_with_a_code_then_logout(client, db, otp_codes):
    member = make_user(db)

    assert client.post("/api/v1/auth/verify-otp", json={"email": member.email, "otp": "000000"}).status_code == 401
    token = login(client, member.email, otp_codes)

    assert client.get("/api/v1/auth/me", headers=bearer(token)).json()["data"]["email"] == member.email
    assert client.get("/api/v1/sessions", headers=bearer(token)).status_code == 200

    assert client.post("/api/v1/auth/logout", headers=bearer(token)).status_code == 200
    assert client.get("/api/v1/auth/me", headers=bearer(token)).status_code == 401


def test_journey_a_code_cannot_be_guessed_or_reused(client, db, otp_codes):
    member = make_user(db)
    client.post("/api/v1/auth/send-otp", json={"email": member.email})
    real = otp_codes[-1]
    wrong = "000000" if real != "000000" else "111111"

    for _ in range(5):
        assert client.post("/api/v1/auth/verify-otp", json={"email": member.email, "otp": wrong}).status_code == 401
    # five misses burnt the code: even the right one no longer works
    assert client.post("/api/v1/auth/verify-otp", json={"email": member.email, "otp": real}).status_code == 401
    # and a new code cannot be asked for right away
    assert client.post("/api/v1/auth/send-otp", json={"email": member.email}).status_code == 429


# --- 2. QR presence --------------------------------------------------------------------------------------------------


def test_journey_a_séance_taken_with_the_qr_code(client, db):
    secretary = in_commission(db, "Secrétariat", make_user(db))
    first, second, late = make_user(db), make_user(db), make_user(db)
    admin = make_user(db, role="admin")

    created = client.post(
        "/api/v1/sessions",
        json={"title": "Séance du jeudi", "type": "workshop", "date": date.today().isoformat(), "startTime": "19:00", "endTime": "21:00", "maxParticipants": 30},
        headers=auth_headers(admin),
    )
    session_id = created.json()["data"]["id"]

    opened = client.post(f"/api/v1/attendance/sessions/{session_id}/scan-session", headers=auth_headers(secretary))
    code = opened.json()["data"]["code"]
    assert opened.status_code == 200 and opened.json()["data"]["scanUrl"].endswith(code)

    for person in (first, second):
        scan = client.post("/api/v1/attendance/scan", json={"code": code}, headers=auth_headers(person))
        assert scan.status_code == 200 and scan.json()["data"]["alreadyRecorded"] is False
    again = client.post("/api/v1/attendance/scan", json={"code": code}, headers=auth_headers(first))
    assert again.json()["data"]["alreadyRecorded"] is True

    closed = client.post(f"/api/v1/attendance/sessions/{session_id}/scan-session/close", headers=auth_headers(secretary))
    assert closed.json()["data"]["closed"] is True
    assert client.post("/api/v1/attendance/scan", json={"code": code}, headers=auth_headers(late)).status_code == 410

    # the Secretary adds the latecomer by hand, then corrects a mistake
    assert client.post(
        f"/api/v1/attendance/sessions/{session_id}/records", json={"userIds": [str(late.id)], "present": True}, headers=auth_headers(secretary)
    ).json()["data"]["updated"] == 1
    client.post(
        f"/api/v1/attendance/sessions/{session_id}/records", json={"userIds": [str(second.id)], "present": False}, headers=auth_headers(secretary)
    )

    records = client.get(f"/api/v1/attendance/sessions/{session_id}/records", headers=auth_headers(secretary)).json()["data"]
    assert {r["userId"]: (r["present"], r["method"]) for r in records} == {
        str(first.id): (True, "qr"), str(second.id): (False, "manual"), str(late.id): (True, "manual"),
    }
    trail = client.get("/api/v1/audit-log?action=attendance.set", headers=auth_headers(admin)).json()["data"]
    assert trail["total"] == 2  # the manual entry and the correction are traced


# --- 3. guest to member ------------------------------------------------------------------------------------------------


def test_journey_a_guest_becomes_a_member(client, db, otp_codes, sent_emails):
    admin = make_user(db, role="admin")
    integration = in_commission(db, "Intégration", make_user(db))
    secretary = in_commission(db, "Secrétariat", make_user(db))
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    session_id = client.post(
        "/api/v1/sessions",
        json={"title": "Séance d'accueil", "type": "workshop", "date": tomorrow, "startTime": "19:00", "endTime": "21:00", "maxParticipants": 30},
        headers=auth_headers(admin),
    ).json()["data"]["id"]

    # the invitation, its link, and the guest's first login
    guest_email = f"guest-{uuid.uuid4().hex[:8]}@example.com"
    assert client.post("/api/v1/invites", json={"email": guest_email, "sessionId": session_id}, headers=auth_headers(admin)).status_code == 200
    code = db.query(SessionInvite).filter_by(email=guest_email).one().code
    assert client.get(f"/api/v1/invites/validate/{code}").json()["valid"] is True
    assert client.post("/api/v1/auth/send-otp-invite", json={"code": code}).status_code == 200
    registered = client.post(
        "/api/v1/auth/register-guest",
        json={"code": code, "firstName": "Camille", "lastName": "Invitée", "otp": otp_codes[-1]},
    )
    assert registered.status_code == 200, registered.text
    guest_token = registered.json()["data"]["accessToken"]

    # the guest only sees their séance, and nothing of the member area
    listed = client.get("/api/v1/sessions", headers=bearer(guest_token)).json()["data"]["data"]
    assert [s["title"] for s in listed] == ["Séance d'accueil"]
    assert client.get("/api/v1/directory", headers=bearer(guest_token)).status_code in (401, 403)
    assert client.get("/api/v1/themes", headers=bearer(guest_token)).status_code == 403

    # the Integration commission sees them and decides
    guests = client.get("/api/v1/integration/guests", headers=auth_headers(integration)).json()["data"]
    guest_id = next(g["id"] for g in guests if g["email"] == guest_email)
    assert client.post(f"/api/v1/integration/guests/{guest_id}/validate", headers=auth_headers(integration)).status_code == 200

    # welcome mail 1 to the new member, notice to the people who must confirm
    assert [m["subject"] for m in sent_emails if m["to_email"] == guest_email and "Bienvenue" in m["subject"]]
    assert any(m["to_email"] == secretary.email and "à confirmer" in m["subject"] for m in sent_emails)

    # now a member: blocked until the profile and the form are done, then free
    member_token = login(client, guest_email, otp_codes)
    assert client.get("/api/v1/directory", headers=bearer(member_token)).status_code == 403
    assert client.patch("/api/v1/users/me", json=PROFILE, headers=bearer(member_token)).status_code == 200
    assert client.post("/api/v1/obligations/forms/image_rights/accept", headers=bearer(member_token)).status_code == 200
    assert client.get("/api/v1/directory", headers=bearer(member_token)).status_code == 200

    # the responsables confirm: welcome mail 2, once
    assert client.post(f"/api/v1/integration/members/{guest_id}/confirm", headers=auth_headers(secretary)).status_code == 200
    assert any(m["to_email"] == guest_email and "confirmée" in m["subject"] for m in sent_emails)
    assert client.post(f"/api/v1/integration/members/{guest_id}/confirm", headers=auth_headers(secretary)).status_code == 409

    audit = client.get(f"/api/v1/audit-log?targetId={guest_id}", headers=auth_headers(admin)).json()["data"]
    assert {e["action"] for e in audit["data"]} >= {"user.promoted_to_member", "user.membership_confirmed"}


def test_journey_a_refused_guest_stays_a_guest(client, db):
    integration = in_commission(db, "Intégration", make_user(db))
    guest = make_user(db, role="guest")
    from app.models.session import Session as SessionModel, SessionRegistration
    from datetime import time

    session = SessionModel(
        id=uuid.uuid4(), title="S", type="workshop", date=date.today() + timedelta(days=1), start_time=time(19, 0), end_time=time(21, 0),
        max_participants=30, registered=1, status="upcoming",
    )
    db.add(session)
    db.commit()
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    db.commit()

    refused = client.post(f"/api/v1/integration/guests/{guest.id}/refuse", json={"reason": "Pas pour nous"}, headers=auth_headers(integration))

    assert refused.status_code == 200
    db.refresh(guest)
    assert guest.role == "guest"
    pending = client.get("/api/v1/integration/guests?decision=pending", headers=auth_headers(integration)).json()["data"]
    assert pending == []


# --- 4. blocked profile ------------------------------------------------------------------------------------------------


def test_journey_a_new_account_is_blocked_until_it_is_complete(client, db, otp_codes):
    member = make_user(db, complete=False)
    token = login(client, member.email, otp_codes)

    blocked = client.get("/api/v1/sessions", headers=bearer(token))
    assert blocked.status_code == 403 and blocked.json()["detail"]["code"] == "OBLIGATIONS_PENDING"
    pending = client.get("/api/v1/obligations", headers=bearer(token)).json()["data"]
    assert pending["complete"] is False and {p["type"] for p in pending["pending"]} == {"profile", "form"}

    assert client.patch("/api/v1/users/me", json=PROFILE, headers=bearer(token)).status_code == 200
    assert client.get("/api/v1/sessions", headers=bearer(token)).status_code == 403  # the form is still pending
    assert client.post("/api/v1/obligations/forms/image_rights/accept", headers=bearer(token)).status_code == 200

    assert client.get("/api/v1/sessions", headers=bearer(token)).status_code == 200
    assert client.get("/api/v1/obligations", headers=bearer(token)).json()["data"] == {"complete": True, "pending": []}
    assert db.query(User).filter_by(id=member.id).one().date_of_birth is not None


def test_journey_a_member_leaves_and_everything_personal_goes(client, db, otp_codes):
    member = make_user(db)
    token = login(client, member.email, otp_codes)
    export = client.get("/api/v1/users/me/export", headers=bearer(token))
    assert export.status_code == 200 and member.email in export.text

    assert client.post("/api/v1/users/me/delete", json={"email": member.email}, headers=bearer(token)).status_code == 200

    assert client.get("/api/v1/auth/me", headers=bearer(token)).status_code == 401
    db.refresh(member)
    assert member.status == "deleted" and member.phone is None and member.email.endswith("@anonymized.example.com")
