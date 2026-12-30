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

import app.models  # noqa: E402  (registers all mappers)
import app.models.questionnaire  # noqa: E402  (not re-exported by app.models, needed for User relationships)
from app.database import Base, get_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.commission import Commission, CommissionMember  # noqa: E402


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


@pytest.fixture
def db():
    """A plain session behaving exactly like the app's own SessionLocal (commits for real,
    against the test database only). Cleaned up by _clean_tables before the next test."""
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db):
    def _get_test_db():
        try:
            yield db
        finally:
            pass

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


def make_award_manager_commission_member(db):
    """A plain member whose active "Vie asso" commission membership grants Awards-manager rights."""
    user = make_user(db, role="member")
    commission = Commission(
        id=uuid.uuid4(),
        name="Vie asso",
        status="active",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=user.id))
    db.commit()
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
