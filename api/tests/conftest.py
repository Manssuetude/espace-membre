"""
Test infra for the Awards test suite.

Runs against a dedicated local Postgres database (manssu_test), never the
development/production database app/database.py connects to by default.
Models use postgresql-dialect columns (UUID, JSONB), so SQLite is not an option.

Setup once, locally: `createdb manssu_test` (trust auth, no password needed).
"""
import importlib.util
import os
import uuid
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://localhost/manssu_test")
# Optional (EM-065): run the app and the fixtures connected as em_api, to prove its rights
# are enough for the code. The schema is still created and cleaned with TEST_DATABASE_URL.
# Example: TEST_APP_DATABASE_URL=postgresql://em_api:<local password>@localhost/manssu_test
TEST_APP_DATABASE_URL = os.environ.get("TEST_APP_DATABASE_URL")

test_engine = create_engine(TEST_DATABASE_URL)
app_engine = create_engine(TEST_APP_DATABASE_URL) if TEST_APP_DATABASE_URL else test_engine
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=app_engine)
OwnerSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

import app.models  # noqa: E402  (registers all mappers)
import app.models.questionnaire  # noqa: E402  (not re-exported by app.models, needed for User relationships)
from app.database import Base, get_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.commission import Commission, CommissionMember, CommissionPermission  # noqa: E402


def _grant_em_api_rights():
    """Same rights as the migrations 27ec4af28567 and 534af3be8470, on the objects create_all made
    (no views nor alembic_version here)."""
    spec = importlib.util.spec_from_file_location(
        "role_em_api", Path(__file__).resolve().parents[1] / "alembic" / "versions" / "27ec4af28567_role_em_api.py"
    )
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    # Tables created after 27ec4af28567 grant their own rights (README, « Migrations », rule 9).
    spec = importlib.util.spec_from_file_location(
        "member_sessions", Path(__file__).resolve().parents[1] / "alembic" / "versions" / "534af3be8470_member_sessions.py"
    )
    sessions_migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sessions_migration)
    present = set(Base.metadata.tables)

    def grant(privileges, names):
        names = [name for name in names if name in present]
        if names:
            connection.execute(text(f"GRANT {privileges} ON {', '.join('public.' + n for n in names)} TO em_api"))

    with test_engine.begin() as connection:
        connection.execute(text("GRANT USAGE ON SCHEMA public TO em_api"))
        grant("SELECT, INSERT, UPDATE", migration.V2_WRITE)
        grant("SELECT", migration.V2_READ)
        grant("DELETE", migration.V2_DELETE)
        grant("SELECT, INSERT, UPDATE", sessions_migration.EM_WRITE)
        grant("DELETE", sessions_migration.EM_DELETE)
        grant("INSERT, UPDATE", migration.V1_ADMIN_WRITE)
        grant("DELETE", migration.V1_ADMIN_DELETE)
        connection.execute(text(f"GRANT USAGE, SELECT ON SEQUENCE {', '.join(migration.V1_ADMIN_SEQUENCES)} TO em_api"))
        # EM-026: the rights no code uses any more are revoked (9e1f3a5c7b20).
        spec = importlib.util.spec_from_file_location(
            "revoke_v1", Path(__file__).resolve().parents[1] / "alembic" / "versions" / "9e1f3a5c7b20_em_api_revoke_v1_admin_seances.py"
        )
        revoke_migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(revoke_migration)
        for statement in revoke_migration.revoke_statements():
            connection.execute(text(statement))
        # EM-026: Awards, themes and questionnaires (b3d5f7a9c1e2).
        spec = importlib.util.spec_from_file_location(
            "revoke_v1_contenus",
            Path(__file__).resolve().parents[1] / "alembic" / "versions" / "b3d5f7a9c1e2_em_api_revoke_v1_admin_contenus.py",
        )
        contenus_migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(contenus_migration)
        for statement in contenus_migration.revoke_statements():
            connection.execute(text(statement))
        # EM-071: DELETE on the work groups again, for the Activités commission (c5e7a9b1d3f4).
        spec = importlib.util.spec_from_file_location(
            "grant_work_groups",
            Path(__file__).resolve().parents[1] / "alembic" / "versions" / "c5e7a9b1d3f4_em_api_delete_work_groups.py",
        )
        work_groups_migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(work_groups_migration)
        for statement in work_groups_migration.grant_statements():
            connection.execute(text(statement))


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    Base.metadata.create_all(bind=test_engine)
    if TEST_APP_DATABASE_URL:
        _grant_em_api_rights()
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(autouse=True)
def _clean_tables():
    """Service code under test calls session.commit() itself, which rules out the usual
    rollback-after-each-test pattern (a commit on a connection-bound session ends the
    outer transaction early). Truncate everything before each test instead."""
    with test_engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    yield


class FakeResend:
    """Stands in for the Resend API in every test (EM-012): no real e-mail ever leaves a test,
    even when the local .env holds a real RESEND_API_KEY.

    Records each call. `latency` simulates the time of one HTTP call to Resend; addresses in
    `refused` are reported as errors of a batch (permissive mode); `fail_batches` makes the
    next batch calls answer 500.
    """

    def __init__(self):
        self.calls = []
        self.latency = 0.0
        self.refused = set()
        self.fail_batches = 0

    @property
    def batch_calls(self):
        return [call for call in self.calls if call["url"].endswith("/emails/batch")]

    @property
    def recipients(self):
        """Every address handed to Resend (single sends and batches), in order."""
        out = []
        for call in self.calls:
            messages = call["json"] if isinstance(call["json"], list) else [call["json"]]
            for message in messages:
                out.append(message["to"][0].rsplit("<", 1)[-1].rstrip(">"))
        return out

    def post(self, url, json=None, headers=None, timeout=None, **kwargs):
        if not url.startswith("https://api.resend.com/"):
            raise AssertionError(f"unexpected outgoing HTTP call in a test: {url}")
        import time as _time
        from unittest.mock import Mock

        if self.latency:
            _time.sleep(self.latency)
        self.calls.append({"url": url, "json": json, "headers": headers or {}})
        response = Mock()
        if url.endswith("/emails/batch") and self.fail_batches:
            self.fail_batches -= 1
            response.status_code = 500
            response.json.return_value = {"message": "internal error"}
            response.text = "internal error"
            return response
        response.status_code = 200
        if url.endswith("/emails/batch"):
            errors = [
                {"index": i, "message": "invalid recipient"}
                for i, message in enumerate(json)
                if message["to"][0].rsplit("<", 1)[-1].rstrip(">") in self.refused
            ]
            response.json.return_value = {
                "data": [{"id": str(uuid.uuid4())} for _ in range(len(json) - len(errors))],
                "errors": errors,
            }
        else:
            response.json.return_value = {"id": str(uuid.uuid4())}
        response.text = ""
        return response


@pytest.fixture(autouse=True)
def resend(monkeypatch):
    """The fake Resend API (see FakeResend), in place for every test."""
    import requests

    from app.core.config import settings
    from app.services import bulk_email_service

    fake = FakeResend()
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_test_not_a_real_key")
    monkeypatch.setattr(requests, "post", fake.post)
    monkeypatch.setattr(bulk_email_service, "RETRY_DELAY_SECONDS", 0)
    return fake


@pytest.fixture
def db():
    """A plain session behaving like the app's own SessionLocal (commits for real, against the
    test database only), for the fixtures and the direct calls of a test. Connected as the
    schema owner: the test data includes rows of tables that only the EB writes (sessions,
    commissions, rooms...). Cleaned up by _clean_tables before the next test."""
    session = OwnerSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db):
    """The routes run on their own session, connected as em_api when TEST_APP_DATABASE_URL is set:
    a route that writes what em_api may not write fails, as in production."""
    def _get_test_db():
        app_session = TestSessionLocal()
        try:
            yield app_session
        finally:
            app_session.close()

    fastapi_app.dependency_overrides[get_db] = _get_test_db
    with TestClient(fastapi_app) as c:
        yield c
    fastapi_app.dependency_overrides.pop(get_db, None)


def make_user(db, role="member", status="active", email=None):
    user = User(
        id=uuid.uuid4(),
        email=email or f"{uuid.uuid4()}@test.local".replace("@test.local", "@example.com"),
        first_name="Test",
        last_name=role.capitalize(),
        role=role,
        status=status,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def grant_capability(commission_id, capability, granted_by, revoked_at=None):
    """Give a capability to a commission the way the EB does (EB-010): written by the
    schema owner, since em_api only reads commission_permissions."""
    with test_engine.begin() as connection:
        connection.execute(
            CommissionPermission.__table__.insert().values(
                commission_id=commission_id, capability=capability,
                granted_by=granted_by, revoked_at=revoked_at,
            )
        )


def make_award_manager_commission_member(db, name="Événements"):
    """A plain member of an active commission that holds the manage_awards capability
    (EB-010): Awards-manager rights, whatever the commission's name."""
    user = make_user(db, role="member")
    commission = Commission(
        id=uuid.uuid4(),
        name=name,
        status="active",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=user.id))
    db.commit()
    # granted_by: any user (FK); the member itself, so no extra admin appears in the test.
    grant_capability(commission.id, "manage_awards", granted_by=user.id)
    db.refresh(user)
    return user


def open_session_token(user) -> str:
    """A JWT bound to a new open session of user, as verify-otp issues it (EM-008)."""
    from app.services.member_session_service import MemberSessionService

    session = TestSessionLocal()
    try:
        member_session = MemberSessionService(session).open(user.id)
        sid = str(member_session.id)
    finally:
        session.close()
    return create_access_token({"sub": str(user.id), "email": user.email, "sid": sid})


def auth_headers(user) -> dict:
    return {"Authorization": f"Bearer {open_session_token(user)}"}


def record_attendance(session, user, method="manual"):
    """A presence in public.session_attendances (EM-017), the source of truth, written by the
    schema owner as the EB does (manual, on_site); the QR scan of the EM writes qr."""
    from app.models.attendance import SessionAttendance

    with test_engine.begin() as connection:
        connection.execute(
            SessionAttendance.__table__.insert().values(session_id=session.id, user_id=user.id, method=method)
        )
