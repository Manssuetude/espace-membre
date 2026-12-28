"""EM-007, audit fixes: resource ownership, login codes, logs.

Fictitious data only (addresses @example.com).
"""
import io
import logging
import uuid
from datetime import datetime, timedelta, timezone

import pytest

import app.api.v1.auth as auth_routes
import app.main as app_main
from app.core.log_privacy import MaskingFormatter, mask_email, mask_sensitive
from app.models.otp import OTP
from app.models.resource import Resource
from app.services import otp_service
from app.services.auth_service import (
    ACCOUNT_SUSPENDED_MESSAGE,
    GENERIC_OTP_SENT_MESSAGE,
    send_otp_email_task,
)
from app.services.session_service import GUEST_ACCESS_ENDED_MESSAGE
from tests.conftest import auth_headers, make_user


# ---------------------------------------------------------------- resources


def make_resource(db, author):
    resource = Resource(
        id=uuid.uuid4(),
        title="Ressource",
        description="Description",
        type="file",
        link="https://example.com/ressource",
        status="approved",
        created_by=author.id if author else None,
    )
    db.add(resource)
    db.commit()
    return resource


def patch_title(client, resource, user, title="Nouveau titre"):
    return client.patch(f"/api/v1/resources/{resource.id}", json={"title": title}, headers=auth_headers(user))


def test_member_cannot_update_someone_elses_resource(client, db):
    author, other = make_user(db), make_user(db)
    resource = make_resource(db, author)
    response = patch_title(client, resource, other, "Piraté")
    assert response.status_code == 403
    db.refresh(resource)
    assert resource.title == "Ressource"


def test_author_can_update_own_resource(client, db):
    author = make_user(db)
    resource = make_resource(db, author)
    assert patch_title(client, resource, author).status_code == 200
    db.refresh(resource)
    assert resource.title == "Nouveau titre"


@pytest.mark.parametrize("role", ["admin", "super_admin"])
def test_v1_admin_keeps_update_rights(client, db, role):
    resource = make_resource(db, make_user(db))
    assert patch_title(client, resource, make_user(db, role=role)).status_code == 200


def test_resource_without_author_is_admin_only(client, db):
    resource = make_resource(db, None)
    assert patch_title(client, resource, make_user(db)).status_code == 403
    assert patch_title(client, resource, make_user(db, role="admin")).status_code == 200


def test_unknown_resource_is_404(client, db):
    response = client.patch(f"/api/v1/resources/{uuid.uuid4()}", json={"title": "x"}, headers=auth_headers(make_user(db)))
    assert response.status_code == 404


# ---------------------------------------------------------------- login codes


@pytest.fixture
def sent_codes(monkeypatch):
    """Records the codes the API would e-mail, instead of e-mailing them."""
    sent = []
    monkeypatch.setattr(auth_routes, "send_otp_email_task", lambda delivery: sent.append(delivery))
    return sent


def ask_code(client, email):
    return client.post("/api/v1/auth/send-otp", json={"email": email})


def verify(client, email, code):
    return client.post("/api/v1/auth/verify-otp", json={"email": email, "otp": code})


def wrong_code(code):
    return "000000" if code != "000000" else "111111"


def test_code_is_stored_hashed_only(client, db, sent_codes):
    user = make_user(db)
    assert ask_code(client, user.email).status_code == 200
    code = sent_codes[-1].code
    row = db.query(OTP).filter(OTP.email == user.email).one()
    assert row.code is None
    assert row.code_hash and len(row.code_hash) == 64 and code not in row.code_hash

    response = verify(client, user.email, code)
    assert response.status_code == 200
    assert response.json()["data"]["accessToken"]


def test_code_is_single_use(client, db, sent_codes):
    user = make_user(db)
    ask_code(client, user.email)
    code = sent_codes[-1].code
    assert verify(client, user.email, code).status_code == 200
    assert verify(client, user.email, code).status_code == 401


def test_five_wrong_codes_lock_the_address_for_15_minutes(client, db, sent_codes):
    user = make_user(db)
    ask_code(client, user.email)
    code = sent_codes[-1].code
    for _ in range(otp_service.MAX_FAILED_ATTEMPTS):
        assert verify(client, user.email, wrong_code(code)).status_code == 401

    # Locked: even the right code fails, and no new code is sent
    assert verify(client, user.email, code).status_code == 401
    before = len(sent_codes)
    response = ask_code(client, user.email)
    assert response.status_code == 200 and response.json()["message"] == GENERIC_OTP_SENT_MESSAGE
    assert len(sent_codes) == before

    row = db.query(OTP).filter(OTP.email == user.email).one()
    assert row.attempts == 5 and row.used is True
    assert row.locked_until - datetime.now(timezone.utc) > timedelta(minutes=14)

    # 15 minutes later: a new code can be asked and works
    row.locked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    ask_code(client, user.email)
    assert len(sent_codes) == before + 1
    assert verify(client, user.email, sent_codes[-1].code).status_code == 200


def test_at_most_five_codes_per_address_and_per_hour(client, db, sent_codes):
    user = make_user(db)
    for _ in range(otp_service.MAX_REQUESTS_PER_HOUR):
        ask_code(client, user.email)
    assert len(sent_codes) == 5
    response = ask_code(client, user.email)
    assert response.status_code == 200 and response.json()["message"] == GENERIC_OTP_SENT_MESSAGE
    assert len(sent_codes) == 5

    # An hour later the address may ask again
    db.query(OTP).filter(OTP.email == user.email).update({"created_at": datetime.utcnow() - timedelta(minutes=61)})
    db.commit()
    ask_code(client, user.email)
    assert len(sent_codes) == 6


def test_same_answer_whatever_the_address(client, db, sent_codes):
    member = make_user(db)
    suspended = make_user(db, status="suspended")
    guest_without_session = make_user(db, role="guest")
    answers = [ask_code(client, email) for email in (
        member.email, "inconnu@example.com", suspended.email, guest_without_session.email,
    )]
    assert {r.status_code for r in answers} == {200}
    bodies = [r.json() for r in answers]
    assert all(body == bodies[0] for body in bodies)
    assert bodies[0]["message"] == GENERIC_OTP_SENT_MESSAGE
    # The unknown address gets no e-mail, but is limited like any other
    assert "inconnu@example.com" not in [d.to_email for d in sent_codes]
    assert db.query(OTP).filter(OTP.email == "inconnu@example.com").count() == 1


def test_right_code_on_suspended_account_gives_reason_without_token(client, db, sent_codes):
    user = make_user(db, status="suspended")
    ask_code(client, user.email)
    response = verify(client, user.email, sent_codes[-1].code)
    assert response.status_code == 403
    assert response.json()["detail"] == ACCOUNT_SUSPENDED_MESSAGE
    assert "accessToken" not in response.text


def test_right_code_for_guest_whose_access_ended_gives_reason(client, db, sent_codes):
    guest = make_user(db, role="guest")
    ask_code(client, guest.email)
    response = verify(client, guest.email, sent_codes[-1].code)
    assert response.status_code == 403
    assert response.json()["detail"] == GUEST_ACCESS_ENDED_MESSAGE
    assert "accessToken" not in response.text


def test_wrong_code_on_suspended_account_says_nothing(client, db, sent_codes):
    user = make_user(db, status="suspended")
    ask_code(client, user.email)
    response = verify(client, user.email, wrong_code(sent_codes[-1].code))
    assert response.status_code == 401
    assert "suspendu" not in response.text


def test_plain_v1_code_is_no_longer_accepted(client, db):
    user = make_user(db)
    db.add(OTP(email=user.email, code="123456", expires_at=datetime.utcnow() + timedelta(minutes=10)))
    db.commit()
    assert verify(client, user.email, "123456").status_code == 401


def test_rows_older_than_24_hours_are_deleted(client, db, sent_codes):
    old = OTP(email="ancien@example.com", code_hash="x", expires_at=datetime.utcnow(),
              created_at=datetime.utcnow() - timedelta(hours=25))
    db.add(old)
    db.commit()
    old_id = old.id
    ask_code(client, "ancien@example.com")
    rows = db.query(OTP).filter(OTP.email == "ancien@example.com").all()
    assert len(rows) == 1 and rows[0].id != old_id


# ---------------------------------------------------------------- logs


def test_masking_helpers():
    assert mask_email("toto@example.com") == "t***@example.com"
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl"
    masked = mask_sensitive(f"user toto@example.com sent Bearer {jwt} and {jwt}")
    assert "toto@" not in masked and "eyJ" not in masked
    assert "t***@example.com" in masked and "Bearer <JWT>" in masked


def test_app_handlers_mask_their_output():
    handlers = [h for h in logging.getLogger().handlers if h.formatter is not None
                and h in (app_main.console_handler, getattr(app_main, "file_handler", None))]
    assert handlers and all(isinstance(h.formatter, MaskingFormatter) for h in handlers)


def test_logs_of_a_full_login_hold_no_token_nor_personal_data(client, db, sent_codes):
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(MaskingFormatter("%(levelname)s %(name)s %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        user = make_user(db, email="toto.durand@example.com")
        user.first_name, user.last_name = "Toto", "Durand"
        db.commit()
        ask_code(client, user.email)
        code = sent_codes[-1].code
        send_otp_email_task(sent_codes[-1])  # the real e-mail task (no Resend key in tests: it logs and gives up)
        token = verify(client, user.email, code).json()["data"]["accessToken"]
        response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}", "Cookie": "session=abc"})
        assert response.status_code == 200 and response.headers["X-Request-ID"]
        logging.getLogger("test").info("forgotten log with %s and %s", user.email, token)
    finally:
        root.removeHandler(handler)

    logs = stream.getvalue()
    assert "POST /api/v1/auth/send-otp -> 200" in logs
    assert "GET /api/v1/auth/me -> 200" in logs
    for secret in ("toto.durand@example.com", code, token, "Durand", "session=abc", '"otp"'):
        assert secret not in logs, secret
    assert "t***@example.com" in logs
