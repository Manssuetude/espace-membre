"""EM-008: member sessions (a real logout) and HTTP security headers.

Fictitious data only (addresses @example.com).
"""
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import app.api.v1.auth as auth_routes
from app.core.config import settings
from app.core.security import create_access_token, verify_token
from app.core.security_headers import SECURITY_HEADERS
from app.models.member_session import MemberSession
from app.services.member_session_service import MemberSessionService
from app.services.user_service import UserService
from tests.conftest import make_user, open_session_token

ME = "/api/v1/auth/me"
LOGOUT = "/api/v1/auth/logout"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def session_of(db, token) -> MemberSession:
    db.expire_all()
    return db.get(MemberSession, uuid.UUID(verify_token(token)["sid"]))


def age(db, token, **delta):
    """Moves a session back in time (created_at, last_seen_at, expires_at)."""
    row = session_of(db, token)
    shift = timedelta(**delta)
    row.created_at -= shift
    row.last_seen_at -= shift
    row.expires_at -= shift
    db.commit()
    return row


# ---------------------------------------------------------------- login and logout


def test_login_opens_a_session_and_puts_its_id_in_the_jwt(client, db, monkeypatch):
    sent = []
    monkeypatch.setattr(auth_routes, "send_otp_email_task", lambda delivery: sent.append(delivery))
    user = make_user(db, email="toto.martin@example.com")
    client.post("/api/v1/auth/send-otp", json={"email": user.email})
    response = client.post("/api/v1/auth/verify-otp", json={"email": user.email, "otp": sent[-1].code})
    assert response.status_code == 200
    token = response.json()["data"]["accessToken"]

    row = session_of(db, token)
    assert row is not None and row.user_id == user.id and row.revoked_at is None
    assert abs(row.expires_at - datetime.fromtimestamp(verify_token(token)["exp"], timezone.utc)) < timedelta(minutes=1)
    assert client.get(ME, headers=bearer(token)).status_code == 200


def test_a_token_used_after_logout_is_refused(client, db):
    user = make_user(db)
    token = open_session_token(user)
    assert client.get(ME, headers=bearer(token)).status_code == 200

    assert client.post(LOGOUT, headers=bearer(token)).status_code == 200
    assert session_of(db, token).revoked_at is not None
    response = client.get(ME, headers=bearer(token))
    assert response.status_code == 401
    assert client.post(LOGOUT, headers=bearer(token)).status_code == 401


def test_logout_closes_only_the_device_used(client, db):
    user = make_user(db)
    phone, laptop = open_session_token(user), open_session_token(user)
    assert client.post(LOGOUT, headers=bearer(phone)).status_code == 200

    assert client.get(ME, headers=bearer(phone)).status_code == 401
    assert client.get(ME, headers=bearer(laptop)).status_code == 200


def test_a_token_without_sid_is_refused(client, db):
    """Tokens issued before EM-008: members log in again once."""
    user = make_user(db)
    old_token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})
    assert client.get(ME, headers=bearer(old_token)).status_code == 401


@pytest.mark.parametrize("sid", ["not-a-uuid", str(uuid.uuid4())])
def test_a_token_with_an_unknown_sid_is_refused(client, db, sid):
    user = make_user(db)
    token = create_access_token({"sub": str(user.id), "email": user.email, "sid": sid})
    assert client.get(ME, headers=bearer(token)).status_code == 401


def test_a_session_of_another_member_is_refused(client, db):
    toto, titi = make_user(db), make_user(db)
    sid = verify_token(open_session_token(toto))["sid"]
    forged = create_access_token({"sub": str(titi.id), "email": titi.email, "sid": sid})
    assert client.get(ME, headers=bearer(forged)).status_code == 401


def test_an_expired_session_is_refused(client, db):
    user = make_user(db)
    token = open_session_token(user)
    row = session_of(db, token)
    now = datetime.now(timezone.utc)
    row.created_at = now - timedelta(days=8)
    row.expires_at = now - timedelta(minutes=1)  # past expires_at, still active a minute ago
    row.last_seen_at = now - timedelta(minutes=1)
    db.commit()
    assert client.get(ME, headers=bearer(token)).status_code == 401


def test_a_session_idle_for_24_hours_is_refused(client, db):
    user = make_user(db)
    token = open_session_token(user)
    row = session_of(db, token)
    row.last_seen_at -= timedelta(minutes=settings.SESSION_IDLE_TIMEOUT_MINUTES + 1)
    db.commit()
    assert client.get(ME, headers=bearer(token)).status_code == 401


def test_last_seen_is_written_at_most_every_few_minutes(client, db):
    user = make_user(db)
    token = open_session_token(user)
    row = session_of(db, token)
    first = row.last_seen_at = row.last_seen_at - timedelta(minutes=1)
    db.commit()
    client.get(ME, headers=bearer(token))
    assert session_of(db, token).last_seen_at == first  # 1 min ago: not written

    row = session_of(db, token)
    row.last_seen_at -= timedelta(minutes=settings.SESSION_TOUCH_INTERVAL_MINUTES)
    db.commit()
    client.get(ME, headers=bearer(token))
    assert datetime.now(timezone.utc) - session_of(db, token).last_seen_at < timedelta(minutes=1)


# ---------------------------------------------------------------- suspension


def test_suspension_by_the_v1_admin_revokes_every_session(client, db, monkeypatch):
    monkeypatch.setattr("app.services.user_service.EmailService.send_account_suspended_email", lambda *a, **k: True)
    user = make_user(db)
    phone, laptop = open_session_token(user), open_session_token(user)
    UserService(db).suspend_user(str(user.id), "super_admin")

    assert session_of(db, phone).revoked_at is not None and session_of(db, laptop).revoked_at is not None
    user.status = "active"  # reactivated: the old sessions stay closed
    db.commit()
    assert client.get(ME, headers=bearer(phone)).status_code == 401
    assert client.get(ME, headers=bearer(laptop)).status_code == 401


def test_suspension_written_elsewhere_closes_sessions_at_the_next_request(client, db):
    """The EB writes users.status in v2: the EM closes the sessions on the next request."""
    user = make_user(db)
    token = open_session_token(user)
    user.status = "suspended"
    db.commit()
    assert client.get(ME, headers=bearer(token)).status_code == 401
    assert session_of(db, token).revoked_at is not None

    user.status = "active"
    db.commit()
    assert client.get(ME, headers=bearer(token)).status_code == 401


# ---------------------------------------------------------------- cleanup


def test_the_daily_cron_deletes_sessions_ended_for_30_days(client, db, mocker):
    mocker.patch.object(settings, "CRON_SECRET", "test-secret")
    user = make_user(db)
    recent = open_session_token(user)
    expired_long_ago = open_session_token(user)
    age(db, expired_long_ago, days=7 + settings.SESSION_RETENTION_DAYS + 1)
    idle_long_ago = open_session_token(user)
    session_of(db, idle_long_ago).last_seen_at -= timedelta(days=settings.SESSION_RETENTION_DAYS + 2)
    db.commit()
    revoked_long_ago = open_session_token(user)
    session_of(db, revoked_long_ago).revoked_at = datetime.now(timezone.utc) - timedelta(days=31)
    db.commit()
    revoked_lately = open_session_token(user)
    MemberSessionService(db).revoke(session_of(db, revoked_lately))

    response = client.get("/api/v1/awards/cron/tick", headers={"Authorization": "Bearer test-secret"})
    assert response.status_code == 200, response.text
    assert response.json()["data"]["member_sessions_purged"] == 3
    assert session_of(db, recent) is not None and session_of(db, revoked_lately) is not None
    for token in (expired_long_ago, idle_long_ago, revoked_long_ago):
        assert session_of(db, token) is None


# ---------------------------------------------------------------- security headers


@pytest.mark.parametrize("path, expected_status", [
    ("/api/v1/health", None), (ME, 403), ("/api/v1/does-not-exist", 404),
])
def test_security_headers_on_api_responses(client, path, expected_status):
    response = client.get(path)
    if expected_status:
        assert response.status_code == expected_status
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "max-age=" in response.headers["Strict-Transport-Security"]


def test_security_headers_on_a_cors_preflight(client):
    response = client.options(ME, headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert response.headers["X-Frame-Options"] == "DENY"


VERCEL_JSON = Path(__file__).resolve().parents[2] / "vercel.json"


def web_headers(path):
    config = json.loads(VERCEL_JSON.read_text(encoding="utf-8"))
    found = {}
    for rule in config.get("headers", []):
        if re.fullmatch(rule["source"], path):
            found.update({h["key"]: h["value"] for h in rule["headers"]})
    return found


@pytest.mark.parametrize("path", ["/", "/auth/login", "/sessions/42", "/assets/index-abc123.js"])
def test_web_app_gets_the_same_headers_and_a_report_only_csp(path):
    headers = web_headers(path)
    for name, value in SECURITY_HEADERS.items():
        assert headers[name] == value
    assert "Content-Security-Policy" not in headers  # Report-Only first, blocking later
    csp = headers["Content-Security-Policy-Report-Only"]
    for directive in ("default-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "https://maps.googleapis.com"):
        assert directive in csp


@pytest.mark.parametrize("path", ["/api/v1/health", "/api/v1/auth/me"])
def test_api_paths_get_their_headers_from_the_api_only(path):
    assert web_headers(path) == {}
