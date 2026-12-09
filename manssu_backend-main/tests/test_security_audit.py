"""Regression tests for the RGPD audit findings (EM-006): resource ownership,
OTP brute force protection and hashed storage, sensitive data in logs."""
import logging
import uuid
from datetime import datetime, timedelta

import pytest

from app.core.log_redaction import REDACTED, redact
from app.models.otp import OTP
from app.models.resource import Resource
from app.services import auth_service as auth_service_module
from app.services.auth_service import AuthService, MAX_OTP_ATTEMPTS
from app.services.email_service import ResendEmailService
from tests.conftest import auth_headers, make_user


@pytest.fixture(autouse=True)
def _no_real_email(monkeypatch):
    """Keep the real send_otp_email path (and its logging) but stub the HTTP call to
    Resend. Every code actually emailed is recorded."""
    sent: list[str] = []
    real_generate = auth_service_module.generate_otp

    def recording_generate(*args, **kwargs):
        code = real_generate(*args, **kwargs)
        sent.append(code)
        return code

    monkeypatch.setattr(auth_service_module, "generate_otp", recording_generate)
    monkeypatch.setattr(ResendEmailService, "_send_email", lambda self, **kwargs: True)
    return sent


@pytest.fixture
def sent_codes(_no_real_email):
    return _no_real_email


def make_resource(db, owner):
    resource = Resource(
        id=uuid.uuid4(),
        title="Original",
        description="Original description",
        type="link",
        link="https://example.com/original",
        status="approved",
        created_by=owner.id,
    )
    db.add(resource)
    db.commit()
    return resource


# --- IDOR on PATCH /resources/{id} -------------------------------------------------


def test_member_cannot_update_someone_elses_resource(client, db):
    owner = make_user(db)
    intruder = make_user(db)
    resource = make_resource(db, owner)

    response = client.patch(
        f"/api/v1/resources/{resource.id}",
        json={"title": "Hijacked"},
        headers=auth_headers(intruder),
    )

    assert response.status_code == 403
    db.refresh(resource)
    assert resource.title == "Original"


def test_owner_can_update_own_resource(client, db):
    owner = make_user(db)
    resource = make_resource(db, owner)

    response = client.patch(
        f"/api/v1/resources/{resource.id}",
        json={"title": "Edited"},
        headers=auth_headers(owner),
    )

    assert response.status_code == 200
    db.refresh(resource)
    assert resource.title == "Edited"


def test_admin_can_update_any_resource(client, db):
    owner = make_user(db)
    admin = make_user(db, role="admin")
    resource = make_resource(db, owner)

    response = client.patch(
        f"/api/v1/resources/{resource.id}",
        json={"title": "Moderated"},
        headers=auth_headers(admin),
    )

    assert response.status_code == 200


def test_updating_unknown_resource_is_404(client, db):
    member = make_user(db)
    response = client.patch(
        f"/api/v1/resources/{uuid.uuid4()}",
        json={"title": "x"},
        headers=auth_headers(member),
    )
    assert response.status_code == 404


# --- OTP storage ----------------------------------------------------------------------


def test_otp_is_not_stored_in_clear(db, sent_codes):
    user = make_user(db)
    AuthService(db).send_otp(user.email)

    stored = db.query(OTP).filter(OTP.email == user.email).one()
    assert sent_codes[0] != stored.code
    assert sent_codes[0] not in stored.code


def test_correct_otp_logs_in(db, sent_codes):
    user = make_user(db)
    service = AuthService(db)
    service.send_otp(user.email)

    result = service.verify_otp(user.email, sent_codes[0])

    assert result is not None
    assert result.user.email == user.email


def test_otp_cannot_be_replayed(db, sent_codes):
    user = make_user(db)
    service = AuthService(db)
    service.send_otp(user.email)
    code = sent_codes[0]

    assert service.verify_otp(user.email, code) is not None
    assert service.verify_otp(user.email, code) is None


# --- OTP brute force --------------------------------------------------------------------


def wrong_code(real: str) -> str:
    return "000000" if real != "000000" else "111111"


def test_otp_is_invalidated_after_too_many_failures(db, sent_codes):
    user = make_user(db)
    service = AuthService(db)
    service.send_otp(user.email)
    real = sent_codes[0]

    for _ in range(MAX_OTP_ATTEMPTS):
        assert service.verify_otp(user.email, wrong_code(real)) is None

    # The right code no longer works once the attempt budget is spent
    assert service.verify_otp(user.email, real) is None


def test_failures_below_the_limit_do_not_lock_the_code(db, sent_codes):
    user = make_user(db)
    service = AuthService(db)
    service.send_otp(user.email)
    real = sent_codes[0]

    for _ in range(MAX_OTP_ATTEMPTS - 1):
        assert service.verify_otp(user.email, wrong_code(real)) is None

    assert service.verify_otp(user.email, real) is not None


def test_send_otp_is_throttled(client, db, sent_codes):
    user = make_user(db)

    first = client.post("/api/v1/auth/send-otp", json={"email": user.email})
    second = client.post("/api/v1/auth/send-otp", json={"email": user.email})

    assert first.status_code == 200
    assert second.status_code == 429
    assert len(sent_codes) == 1


def test_send_otp_allowed_again_after_cooldown(db, sent_codes):
    user = make_user(db)
    service = AuthService(db)
    service.send_otp(user.email)
    db.query(OTP).filter(OTP.email == user.email).update(
        {"created_at": datetime.utcnow() - timedelta(minutes=5)}
    )
    db.commit()

    service.send_otp(user.email)

    assert len(sent_codes) == 2


def test_verify_otp_endpoint_rejects_wrong_code_with_401(client, db, sent_codes):
    user = make_user(db)
    client.post("/api/v1/auth/send-otp", json={"email": user.email})

    response = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": user.email, "otp": wrong_code(sent_codes[0])},
    )

    assert response.status_code == 401


# --- Logs ----------------------------------------------------------------------------------


def test_redact_masks_sensitive_fields_recursively():
    payload = {
        "accessToken": "jwt.value.here",
        "otp": "123456",
        "code": "654321",
        "phone": "0600000000",
        "address": "1 rue de Paris",
        "data": {"user": {"email": "a@b.fr", "password": "secret"}, "items": [{"token": "t"}]},
        "title": "kept",
    }

    cleaned = redact(payload)

    assert cleaned["accessToken"] == REDACTED
    assert cleaned["otp"] == REDACTED
    assert cleaned["code"] == REDACTED
    assert cleaned["phone"] == REDACTED
    assert cleaned["address"] == REDACTED
    assert cleaned["data"]["user"]["password"] == REDACTED
    assert cleaned["data"]["items"][0]["token"] == REDACTED
    assert cleaned["title"] == "kept"
    # The original payload is never mutated
    assert payload["accessToken"] == "jwt.value.here"


def test_request_logs_never_contain_otp_or_jwt(client, db, sent_codes, caplog):
    user = make_user(db)
    caplog.set_level(logging.INFO)
    client.post("/api/v1/auth/send-otp", json={"email": user.email})
    code = sent_codes[0]

    response = client.post("/api/v1/auth/verify-otp", json={"email": user.email, "otp": code})
    assert response.status_code == 200
    token = response.json()["data"]["accessToken"]

    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert token not in logged
    assert f'"otp": "{code}"' not in logged
    assert f"OTP Code: {code}" not in logged


def test_profile_data_is_not_logged(client, db, caplog):
    member = make_user(db)
    caplog.set_level(logging.INFO)

    client.patch(
        "/api/v1/users/me",
        json={"phone": "0611223344", "address": "12 rue des Lilas"},
        headers=auth_headers(member),
    )

    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert "0611223344" not in logged
    assert "12 rue des Lilas" not in logged


def test_a_successful_login_does_not_block_the_next_code(db, sent_codes):
    user = make_user(db)
    service = AuthService(db)
    service.send_otp(user.email)
    assert service.verify_otp(user.email, sent_codes[0]) is not None

    service.send_otp(user.email)  # no 60 second wait after a clean login

    assert len(sent_codes) == 2


def test_a_code_burnt_by_wrong_guesses_still_blocks_a_new_one(db, sent_codes):
    from app.services.auth_service import OTPRateLimited

    user = make_user(db)
    service = AuthService(db)
    service.send_otp(user.email)
    for _ in range(MAX_OTP_ATTEMPTS):
        service.verify_otp(user.email, wrong_code(sent_codes[0]))

    with pytest.raises(OTPRateLimited):
        service.send_otp(user.email)
