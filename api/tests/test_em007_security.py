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
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

import app.database as app_database
from app.core.log_privacy import MaskingFilter, MaskingFormatter, install_log_masking, mask_email, mask_sensitive
from app.models.otp import OTP
from app.models.resource import Resource
from app.services import otp_service
from app.services.auth_service import (
    ACCOUNT_SUSPENDED_MESSAGE,
    GENERIC_OTP_SENT_MESSAGE,
    send_otp_email_task,
)
from app.services.session_service import GUEST_ACCESS_ENDED_MESSAGE
from tests.conftest import TEST_DATABASE_URL, auth_headers, make_user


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


def test_author_without_capability_can_no_longer_update(client, db):
    """EM-021 replaces the author rule: only a commission with the capability updates."""
    author = make_user(db)
    resource = make_resource(db, author)
    assert patch_title(client, resource, author).status_code == 403
    db.refresh(resource)
    assert resource.title == "Ressource"


@pytest.mark.parametrize("role", ["admin", "super_admin"])
def test_a_v1_admin_without_the_capability_can_no_longer_update(client, db, role):
    """EM-026: the v1 admin of the resources left the EM; only the commissions with the
    capability edit (EM-021)."""
    resource = make_resource(db, make_user(db))
    assert patch_title(client, resource, make_user(db, role=role)).status_code == 403
    db.refresh(resource)
    assert resource.title == "Ressource"


def test_resource_without_author_is_refused_too(client, db):
    resource = make_resource(db, None)
    assert patch_title(client, resource, make_user(db)).status_code == 403
    assert patch_title(client, resource, make_user(db, role="admin")).status_code == 403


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


def test_masking_covers_codes_and_secret_values():
    masked = mask_sensitive("[parameters: {'email_1': 'toto@example.com', 'otp': 'AB12CD', 'code_1': '123456'}]")
    assert "toto@" not in masked and "AB12CD" not in masked and "123456" not in masked
    assert mask_sensitive("code 654321 sent") == "code ****** sent"
    # timestamps, durations and request ids stay readable
    assert mask_sensitive("12:00:01 [a1b2c3d4e5f6] -> 200 (12 ms)") == "12:00:01 [a1b2c3d4e5f6] -> 200 (12 ms)"


def test_the_app_engine_hides_sql_parameters():
    assert app_database.engine.hide_parameters is True
    assert app_database.engine_options("postgresql://em_api:pw@localhost:6543/x")["hide_parameters"] is True
    assert app_database.engine_options("postgresql://em_api:pw@localhost:5432/x")["hide_parameters"] is True


SQL_ERRORS = [
    # the parameters of the statement are copied into the error ("[parameters: {...}]")
    "SELECT id FROM users WHERE email = :email AND no_such_column = 1",
    # Postgres copies the value itself into its message (invalid input syntax ... "<address>")
    "SELECT CAST(:email AS integer)",
]


def sql_error(engine, statement, email):
    with engine.connect() as connection:
        try:
            connection.execute(text(statement), {"email": email})
        except SQLAlchemyError as error:
            return error
    raise AssertionError("the statement should fail")


@pytest.mark.parametrize("statement", SQL_ERRORS)
def test_a_sql_error_leaves_no_full_address_in_the_logs(statement):
    email = "toto.durand@example.com"
    app_engine = create_engine(TEST_DATABASE_URL, **app_database.engine_options(TEST_DATABASE_URL))
    plain_engine = create_engine(TEST_DATABASE_URL)  # no hide_parameters: masking is the only barrier
    try:
        hidden = sql_error(app_engine, statement, email)
        raw = sql_error(plain_engine, statement, email)
    finally:
        app_engine.dispose()
        plain_engine.dispose()
    # hide_parameters drops the "[parameters: ...]" part. psycopg2 binds the parameters on
    # the client, so Postgres may still quote the address in its own message ("LINE 1: ...
    # email = '<address>'"): the masking of the logs is what removes that one.
    assert "[parameters:" not in str(hidden) and "hide_parameters" in str(hidden)
    assert "[parameters:" in str(raw) and email in str(raw)  # the test really puts the address in an exception

    app_stream, plain_stream = io.StringIO(), io.StringIO()
    app_handler = logging.StreamHandler(app_stream)  # formatted like the handlers of app/main.py
    app_handler.setFormatter(MaskingFormatter("%(levelname)s %(message)s"))
    plain_handler = logging.StreamHandler(plain_stream)  # like uvicorn or the Vercel runtime
    plain_handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    logger = logging.getLogger("test.sql")
    logger.addHandler(app_handler)
    logger.addHandler(plain_handler)
    install_log_masking()
    try:
        assert any(isinstance(f, MaskingFilter) for f in plain_handler.filters)
        for error in (hidden, raw):
            try:
                raise error
            except SQLAlchemyError:
                logger.exception("request failed for %s", email)
    finally:
        logger.removeHandler(app_handler)
        logger.removeHandler(plain_handler)

    for logs in (app_stream.getvalue(), plain_stream.getvalue()):
        assert "Traceback" in logs and "sqlalchemy.exc" in logs
        assert email not in logs and "toto.durand@" not in logs
        assert "t***@example.com" in logs
