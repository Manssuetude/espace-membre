"""EM-024 / EM-025 / EM-026: presence by QR code. The Secretary or an admin opens a scan session for
a séance; people scan, log in, and are recorded. The session closes by itself after one hour."""
import uuid
from datetime import date, datetime, time, timedelta

import pytest

from app.models.attendance import Attendance, AttendanceScanSession
from app.models.audit_log import AuditLog
from app.models.commission import Commission, CommissionMember
from app.models.session import Session as SessionModel, SessionRegistration
from app.services.attendance_service import SCAN_WINDOW, AttendanceService
from tests.conftest import auth_headers, make_user


def make_session(db, title="Séance test", status="ongoing"):
    session = SessionModel(
        id=uuid.uuid4(),
        title=title,
        type="workshop",
        date=date.today(),
        start_time=time(19, 0),
        end_time=time(21, 0),
        max_participants=30,
        registered=0,
        status=status,
    )
    db.add(session)
    db.commit()
    return session


def open_scan(client, db, session, actor):
    return client.post(f"/api/v1/attendance/sessions/{session.id}/scan-session", headers=auth_headers(actor))


def scan(client, code, user):
    return client.post("/api/v1/attendance/scan", json={"code": code}, headers=auth_headers(user))


@pytest.fixture
def admin(db):
    return make_user(db, role="admin")


@pytest.fixture
def session(db):
    return make_session(db)


# --- opening and closing ----------------------------------------------------------------------------


def test_admin_opens_a_scan_session_and_gets_a_code_and_link(client, db, admin, session):
    response = open_scan(client, db, session, admin)

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["code"]) >= 16
    assert data["scanUrl"].endswith(f"/presence/{data['code']}")
    assert data["active"] is True
    assert data["sessionId"] == str(session.id)
    assert data["expiresAt"] > data["openedAt"]


def test_the_secretary_can_open_one_too(client, db, session):
    secretary = make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Secrétariat", status="active")
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=secretary.id))
    db.commit()

    assert open_scan(client, db, session, secretary).status_code == 200


def test_a_plain_member_cannot_open_one(client, db, session):
    assert open_scan(client, db, session, make_user(db)).status_code == 403


def test_opening_for_an_unknown_session_is_a_404(client, db, admin):
    response = client.post(f"/api/v1/attendance/sessions/{uuid.uuid4()}/scan-session", headers=auth_headers(admin))

    assert response.status_code == 404


def test_opening_twice_returns_the_same_code(client, db, admin, session):
    first = open_scan(client, db, session, admin).json()["data"]
    second = open_scan(client, db, session, admin).json()["data"]

    assert first["code"] == second["code"]
    assert db.query(AttendanceScanSession).count() == 1


def test_each_opening_gets_a_new_code(client, db, admin, session):
    first = open_scan(client, db, session, admin).json()["data"]
    client.post(f"/api/v1/attendance/sessions/{session.id}/scan-session/close", headers=auth_headers(admin))
    second = open_scan(client, db, session, admin).json()["data"]

    assert first["code"] != second["code"]


def test_closing_stops_the_scans(client, db, admin, session):
    code = open_scan(client, db, session, admin).json()["data"]["code"]
    member = make_user(db)

    closed = client.post(f"/api/v1/attendance/sessions/{session.id}/scan-session/close", headers=auth_headers(admin))

    assert closed.status_code == 200
    assert scan(client, code, member).status_code == 410


def test_state_endpoint_reports_the_active_session_or_nothing(client, db, admin, session):
    url = f"/api/v1/attendance/sessions/{session.id}/scan-session"
    assert client.get(url, headers=auth_headers(admin)).json()["data"] is None

    open_scan(client, db, session, admin)
    state = client.get(url, headers=auth_headers(admin)).json()["data"]
    assert state["active"] is True

    client.post(f"{url}/close", headers=auth_headers(admin))
    assert client.get(url, headers=auth_headers(admin)).json()["data"] is None


def test_opening_and_closing_are_traced(client, db, admin, session):
    open_scan(client, db, session, admin)
    client.post(f"/api/v1/attendance/sessions/{session.id}/scan-session/close", headers=auth_headers(admin))

    actions = [e.action for e in db.query(AuditLog).order_by(AuditLog.created_at)]
    assert actions == ["attendance.scan_opened", "attendance.scan_closed"]


# --- automatic close after one hour -----------------------------------------------------------------


def test_scan_session_expires_one_hour_after_opening(db, admin, session):
    service = AttendanceService(db)
    scan_session = service.open_scan_session(str(session.id), admin)
    member = make_user(db)

    just_before = scan_session.opened_at + SCAN_WINDOW - timedelta(seconds=1)
    just_after = scan_session.opened_at + SCAN_WINDOW + timedelta(seconds=1)

    assert service.scan(scan_session.code, member, now=just_before).already_recorded is False
    other = make_user(db)
    with pytest.raises(AttendanceService.ScanClosed):
        service.scan(scan_session.code, other, now=just_after)


def test_an_expired_session_is_not_reported_as_active_and_can_be_reopened(db, admin, session):
    service = AttendanceService(db)
    first = service.open_scan_session(str(session.id), admin)
    later = first.opened_at + SCAN_WINDOW + timedelta(minutes=5)

    assert service.get_active(str(session.id), now=later) is None
    second = service.open_scan_session(str(session.id), admin, now=later)

    assert second.code != first.code


# --- scanning ---------------------------------------------------------------------------------------


def test_a_member_scan_records_the_presence(client, db, admin, session):
    code = open_scan(client, db, session, admin).json()["data"]["code"]
    member = make_user(db)

    response = scan(client, code, member)

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["sessionTitle"] == session.title
    assert body["alreadyRecorded"] is False
    row = db.query(Attendance).one()
    assert (row.session_id, row.user_id, row.present, row.method) == (session.id, member.id, True, "qr")
    assert row.recorded_at is not None


def test_scanning_twice_is_harmless(client, db, admin, session):
    code = open_scan(client, db, session, admin).json()["data"]["code"]
    member = make_user(db)

    scan(client, code, member)
    again = scan(client, code, member)

    assert again.status_code == 200
    assert again.json()["data"]["alreadyRecorded"] is True
    assert db.query(Attendance).count() == 1


def test_scanning_marks_the_registration_as_attended_and_creates_it_when_missing(client, db, admin, session):
    code = open_scan(client, db, session, admin).json()["data"]["code"]
    registered = make_user(db)
    walk_in = make_user(db)
    db.add(SessionRegistration(session_id=session.id, user_id=registered.id))
    session.registered = 1
    db.commit()

    scan(client, code, registered)
    scan(client, code, walk_in)

    registrations = {r.user_id: r.attended for r in db.query(SessionRegistration).all()}
    assert registrations == {registered.id: True, walk_in.id: True}
    db.refresh(session)
    assert session.registered == 2


def test_an_unknown_code_is_a_404(client, db):
    assert scan(client, "not-a-real-code", make_user(db)).status_code == 404


def test_scanning_requires_an_account(client, db, admin, session):
    code = open_scan(client, db, session, admin).json()["data"]["code"]

    response = client.post("/api/v1/attendance/scan", json={"code": code})

    assert response.status_code in (401, 403)
    assert db.query(Attendance).count() == 0


def test_a_suspended_member_cannot_scan(client, db, admin, session):
    code = open_scan(client, db, session, admin).json()["data"]["code"]

    assert scan(client, code, make_user(db, status="suspended")).status_code == 401


def test_a_guest_invited_to_the_session_can_scan(client, db, admin, session):
    code = open_scan(client, db, session, admin).json()["data"]["code"]
    guest = make_user(db, role="guest")
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    session.registered = 1
    db.commit()

    response = scan(client, code, guest)

    assert response.status_code == 200
    assert db.query(Attendance).filter_by(user_id=guest.id).one().present is True


def test_a_guest_not_invited_to_this_session_cannot_scan(client, db, admin, session):
    code = open_scan(client, db, session, admin).json()["data"]["code"]
    other_session = make_session(db, title="Autre")
    guest = make_user(db, role="guest")
    db.add(SessionRegistration(session_id=other_session.id, user_id=guest.id))
    other_session.registered = 1
    db.commit()

    response = scan(client, code, guest)

    assert response.status_code == 403
    assert db.query(Attendance).count() == 0


def test_the_code_of_one_session_records_presence_only_for_that_session(client, db, admin):
    first, second = make_session(db, "A"), make_session(db, "B")
    code_a = open_scan(client, db, first, admin).json()["data"]["code"]
    open_scan(client, db, second, admin)
    member = make_user(db)

    scan(client, code_a, member)

    assert [a.session_id for a in db.query(Attendance).all()] == [first.id]
