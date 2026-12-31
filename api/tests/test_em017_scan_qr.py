"""EM-017: scan of the attendance QR opened by the EB (public.attendance_windows).

Formula and example from the EB (api/docs/SEANCES_API.md §8): number = Unix time // rotation,
code = HMAC-SHA256(secret, "<window>:<number>") hex, first 32 characters.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.models.attendance import AttendanceWindow, SessionAttendance
from app.models.session import SessionRegistration
from app.services.attendance_scan import qr_code
from tests.conftest import auth_headers, make_user, test_engine
from tests.test_em023_acces_invite import make_session, now_paris

SECRET = "secret-fictif"


def test_the_example_of_the_eb():
    moment = datetime(2027, 1, 10, 18, 30, 14, tzinfo=timezone.utc)
    number = int(moment.timestamp()) // 15
    assert number == 119973720
    assert qr_code(SECRET, "00000000-0000-4000-8000-0000000000f1", number) == "ebd708807ab03b1f06eca9a63489e5ea"


def open_window(db, session=None, closes_in=timedelta(minutes=60), closed=False, status="upcoming"):
    session = session or make_session(db, now_paris() - timedelta(minutes=30), status=status)
    opener = make_user(db)
    now = datetime.now(timezone.utc)
    # Written the way the EB does, by the schema owner: em_api only reads attendance_windows.
    window_id = uuid.uuid4()
    with test_engine.begin() as connection:
        connection.execute(AttendanceWindow.__table__.insert().values(
            id=window_id, session_id=session.id, secret=SECRET, rotation_seconds=15, opened_by=opener.id,
            closes_at=now + closes_in, closed_at=now if closed else None,
        ))
    return db.get(AttendanceWindow, window_id), session


def close_window(db, window):
    with test_engine.begin() as connection:
        connection.execute(
            AttendanceWindow.__table__.update()
            .where(AttendanceWindow.id == window.id)
            .values(closed_at=datetime.now(timezone.utc))
        )
    db.expire_all()


def current_code(window, shift=0):
    number = int(datetime.now(timezone.utc).timestamp()) // window.rotation_seconds + shift
    return qr_code(SECRET, str(window.id), number)


def registered(db, session):
    member = make_user(db)
    db.add(SessionRegistration(session_id=session.id, user_id=member.id))
    db.commit()
    return member


def scan(client, member, window, code):
    return client.post(
        "/api/v1/attendance/scan", json={"windowId": str(window.id), "code": code}, headers=auth_headers(member)
    )


def attendances(db, session):
    db.expire_all()
    return db.query(SessionAttendance).filter(SessionAttendance.session_id == session.id).all()


def test_a_valid_code_records_the_attendance(client, db):
    window, session = open_window(db)
    member = registered(db, session)
    response = scan(client, member, window, current_code(window))
    assert response.status_code == 200, response.text
    assert response.json()["data"]["alreadyRecorded"] is False
    [row] = attendances(db, session)
    assert (row.user_id, row.method, row.window_id, row.recorded_by) == (member.id, "qr", window.id, None)


def test_the_previous_code_is_still_accepted(client, db):
    window, session = open_window(db)
    assert scan(client, registered(db, session), window, current_code(window, shift=-1)).status_code == 200


@pytest.mark.parametrize("shift", [-3, 2])
def test_an_expired_or_future_code_is_refused(client, db, shift):
    window, session = open_window(db)
    response = scan(client, registered(db, session), window, current_code(window, shift=shift))
    assert response.status_code == 410
    assert attendances(db, session) == []


@pytest.mark.parametrize("kind", ["closed", "past_end", "cancelled"])
def test_a_closed_window_is_refused(client, db, kind):
    window, session = open_window(
        db, closed=kind == "closed", closes_in=timedelta(minutes=-1 if kind == "past_end" else 60),
        status="cancelled" if kind == "cancelled" else "upcoming",
    )
    response = scan(client, registered(db, session), window, current_code(window))
    assert response.status_code == 410
    assert attendances(db, session) == []


def test_a_member_not_registered_gets_the_message_of_the_eb(client, db):
    window, session = open_window(db)
    response = scan(client, make_user(db), window, current_code(window))
    assert response.status_code == 403
    assert response.json()["detail"].startswith("Tu n'es pas inscrit(e) à cette séance.")
    assert attendances(db, session) == []


def test_a_second_scan_adds_nothing(client, db):
    window, session = open_window(db)
    member = registered(db, session)
    assert scan(client, member, window, current_code(window)).status_code == 200
    second = scan(client, member, window, current_code(window))
    assert second.status_code == 200
    assert second.json()["data"]["alreadyRecorded"] is True
    assert len(attendances(db, session)) == 1


def test_the_check_token_lets_the_member_log_in_first(client, db):
    window, session = open_window(db)
    response = client.post("/api/v1/attendance/check", json={"windowId": str(window.id), "code": current_code(window)})
    assert response.status_code == 200
    token = response.json()["data"]["scanToken"]
    assert "secret" not in response.text
    # The token is no access token.
    assert client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    member = registered(db, session)
    response = client.post("/api/v1/attendance/scan", json={"scanToken": token}, headers=auth_headers(member))
    assert response.status_code == 200
    assert len(attendances(db, session)) == 1


def test_the_check_refuses_a_wrong_code_and_a_token_of_a_closed_window(client, db):
    window, session = open_window(db)
    assert client.post("/api/v1/attendance/check", json={"windowId": str(window.id), "code": "0" * 32}).status_code == 410
    assert client.post("/api/v1/attendance/check", json={"windowId": "pas-un-id", "code": "0" * 32}).status_code == 410
    token = client.post(
        "/api/v1/attendance/check", json={"windowId": str(window.id), "code": current_code(window)}
    ).json()["data"]["scanToken"]
    close_window(db, window)
    member = registered(db, session)
    response = client.post("/api/v1/attendance/scan", json={"scanToken": token}, headers=auth_headers(member))
    assert response.status_code == 410


def test_a_registered_guest_scans_too(client, db):
    window, session = open_window(db)
    guest = make_user(db, role="guest")
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    db.commit()
    assert scan(client, guest, window, current_code(window)).status_code == 200
