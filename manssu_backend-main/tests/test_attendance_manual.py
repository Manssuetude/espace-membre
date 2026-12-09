"""EM-028 (backend): manual presence entry and quick multi member validation by admins, with
a posteriori correction. One write path serves QR scans, this bulk endpoint and the older
per member endpoint, so the dated history, the registrations and the attendance rate agree."""
import uuid
from datetime import date, time

import pytest

from app.models.attendance import Attendance
from app.models.audit_log import AuditLog
from app.models.commission import Commission, CommissionMember
from app.models.session import Session as SessionModel, SessionRegistration
from tests.conftest import auth_headers, make_user


def make_session(db):
    session = SessionModel(
        id=uuid.uuid4(),
        title="Séance test",
        type="workshop",
        date=date.today(),
        start_time=time(19, 0),
        end_time=time(21, 0),
        max_participants=30,
        registered=0,
        status="completed",
    )
    db.add(session)
    db.commit()
    return session


def records_url(session):
    return f"/api/v1/attendance/sessions/{session.id}/records"


def set_presence(client, session, actor, users, present):
    return client.post(
        records_url(session),
        json={"userIds": [str(u.id) for u in users], "present": present},
        headers=auth_headers(actor),
    )


@pytest.fixture
def admin(db):
    return make_user(db, role="admin")


@pytest.fixture
def session(db):
    return make_session(db)


def attendance_of(db, session, user):
    return db.query(Attendance).filter_by(session_id=session.id, user_id=user.id).one_or_none()


# --- bulk present ---------------------------------------------------------------------------------


def test_bulk_marks_several_members_present_in_one_call(client, db, admin, session):
    members = [make_user(db) for _ in range(3)]

    response = set_presence(client, session, admin, members, True)

    assert response.status_code == 200
    assert response.json()["data"]["updated"] == 3
    for member in members:
        row = attendance_of(db, session, member)
        assert (row.present, row.method, row.recorded_by) == (True, "manual", admin.id)


def test_bulk_creates_missing_registrations_and_counts_them(client, db, admin, session):
    registered, walk_in = make_user(db), make_user(db)
    db.add(SessionRegistration(session_id=session.id, user_id=registered.id))
    session.registered = 1
    db.commit()

    set_presence(client, session, admin, [registered, walk_in], True)

    registrations = {r.user_id: r.attended for r in db.query(SessionRegistration).all()}
    assert registrations == {registered.id: True, walk_in.id: True}
    db.refresh(session)
    assert session.registered == 2


def test_attendance_rate_is_recalculated(client, db, admin, session):
    a, b = make_user(db), make_user(db)
    for user in (a, b):
        db.add(SessionRegistration(session_id=session.id, user_id=user.id))
    session.registered = 2
    db.commit()

    set_presence(client, session, admin, [a], True)

    db.refresh(session)
    assert float(session.attendance_rate) == 50.0


# --- absences and corrections -----------------------------------------------------------------------


def test_bulk_marks_absent_and_keeps_the_history_row(client, db, admin, session):
    member = make_user(db)
    db.add(SessionRegistration(session_id=session.id, user_id=member.id, attended=True))
    session.registered = 1
    db.commit()

    set_presence(client, session, admin, [member], False)

    row = attendance_of(db, session, member)
    assert (row.present, row.method) == (False, "manual")
    assert db.query(SessionRegistration).one().attended is False


def test_correcting_a_qr_presence_to_absent_is_traced_with_before_and_after(client, db, admin, session):
    member = make_user(db)
    set_presence(client, session, admin, [member], True)
    db.query(AuditLog).delete()
    db.commit()

    set_presence(client, session, admin, [member], False)

    (entry,) = db.query(AuditLog).all()
    assert entry.action == "attendance.set"
    assert entry.actor_id == admin.id
    assert entry.target_type == "user" and entry.target_id == str(member.id)
    assert entry.before == {"present": True}
    assert entry.after == {"present": False, "sessionId": str(session.id), "sessionTitle": session.title}
    assert db.query(Attendance).filter_by(user_id=member.id).count() == 1  # corrected in place


def test_repeating_the_same_call_changes_nothing_and_traces_nothing(client, db, admin, session):
    member = make_user(db)
    set_presence(client, session, admin, [member], True)
    traces = db.query(AuditLog).count()

    again = set_presence(client, session, admin, [member], True)

    assert again.json()["data"]["updated"] == 0
    assert db.query(AuditLog).count() == traces


def test_a_first_time_entry_is_traced_without_a_before_value(client, db, admin, session):
    member = make_user(db)

    set_presence(client, session, admin, [member], True)

    (entry,) = db.query(AuditLog).all()
    assert entry.before is None
    assert entry.after["present"] is True


# --- who can be marked ------------------------------------------------------------------------------


def test_unknown_users_and_unregistered_guests_are_skipped_and_reported(client, db, admin, session):
    member = make_user(db)
    guest = make_user(db, role="guest")
    ghost = uuid.uuid4()

    response = client.post(
        records_url(session),
        json={"userIds": [str(member.id), str(guest.id), str(ghost)], "present": True},
        headers=auth_headers(admin),
    )

    data = response.json()["data"]
    assert data["updated"] == 1
    assert sorted(s["userId"] for s in data["skipped"]) == sorted([str(guest.id), str(ghost)])
    assert attendance_of(db, session, guest) is None


def test_a_registered_guest_can_be_marked(client, db, admin, session):
    guest = make_user(db, role="guest")
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    session.registered = 1
    db.commit()

    response = set_presence(client, session, admin, [guest], True)

    assert response.json()["data"]["updated"] == 1


def test_unknown_session_is_a_404(client, db, admin):
    response = client.post(
        f"/api/v1/attendance/sessions/{uuid.uuid4()}/records",
        json={"userIds": [str(make_user(db).id)], "present": True},
        headers=auth_headers(admin),
    )

    assert response.status_code == 404


def test_request_size_is_bounded_and_validated(client, db, admin, session):
    too_many = [str(uuid.uuid4()) for _ in range(201)]

    assert client.post(records_url(session), json={"userIds": too_many, "present": True}, headers=auth_headers(admin)).status_code == 422
    assert client.post(records_url(session), json={"userIds": [], "present": True}, headers=auth_headers(admin)).status_code == 422
    assert client.post(records_url(session), json={"userIds": ["not-a-uuid"], "present": True}, headers=auth_headers(admin)).status_code == 422


# --- permissions ------------------------------------------------------------------------------------


def test_a_plain_member_cannot_enter_presences(client, db, session):
    member = make_user(db)

    assert set_presence(client, session, member, [member], True).status_code == 403
    assert attendance_of(db, session, member) is None


def test_the_secretary_can(client, db, session):
    secretary = make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Secrétariat", status="active")
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=secretary.id))
    db.commit()

    assert set_presence(client, session, secretary, [make_user(db)], True).status_code == 200


# --- reading ----------------------------------------------------------------------------------------


def test_records_are_listed_with_method_and_time(client, db, admin, session):
    member = make_user(db)
    set_presence(client, session, admin, [member], True)

    rows = client.get(records_url(session), headers=auth_headers(admin)).json()["data"]

    assert len(rows) == 1
    row = rows[0]
    assert row["userId"] == str(member.id)
    assert row["name"] == f"{member.first_name} {member.last_name}"
    assert (row["present"], row["method"]) == (True, "manual")
    assert row["recordedAt"]


def test_listing_requires_the_same_rights(client, db, session):
    assert client.get(records_url(session), headers=auth_headers(make_user(db))).status_code == 403


# --- one write path ---------------------------------------------------------------------------------


def test_the_older_per_member_endpoint_also_writes_the_history(client, db, admin, session):
    member = make_user(db)

    response = client.post(
        f"/api/v1/sessions/{session.id}/attendance/{member.id}", json={"attended": True}, headers=auth_headers(admin)
    )

    assert response.status_code == 200
    row = attendance_of(db, session, member)
    assert (row.present, row.method) == (True, "manual")
    assert db.query(SessionRegistration).filter_by(user_id=member.id).one().attended is True


def test_the_older_endpoint_still_refuses_to_mark_an_unregistered_user_absent(client, db, admin, session):
    member = make_user(db)

    response = client.post(
        f"/api/v1/sessions/{session.id}/attendance/{member.id}", json={"attended": False}, headers=auth_headers(admin)
    )

    assert response.status_code == 400
    assert attendance_of(db, session, member) is None


def test_a_qr_scan_updates_the_attendance_rate_too(client, db, admin, session):
    member = make_user(db)
    other = make_user(db)
    db.add(SessionRegistration(session_id=session.id, user_id=other.id))
    session.registered = 1
    session.status = "ongoing"
    db.commit()
    code = client.post(f"/api/v1/attendance/sessions/{session.id}/scan-session", headers=auth_headers(admin)).json()["data"]["code"]

    client.post("/api/v1/attendance/scan", json={"code": code}, headers=auth_headers(member))

    db.refresh(session)
    assert float(session.attendance_rate) == 50.0  # two registrations (the other one, and the walk in), one present
