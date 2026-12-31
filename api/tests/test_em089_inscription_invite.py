"""EM-089 : inscription d'un invité par son code (AuthService.register_guest), figée avant la découpe."""
import uuid
from datetime import datetime, timedelta

from app.models.session import SessionRegistration
from app.models.session_invite import SessionInvite
from app.models.user import User
from app.services.auth_service import AuthService
from tests.conftest import make_user
from tests.test_em023_acces_invite import make_session, now_paris


def _invite(db, email, session):
    code = uuid.uuid4().hex[:16]
    db.add(SessionInvite(code=code, email=email, session_id=session.id,
                         expires_at=datetime.utcnow() + timedelta(days=7), status="pending"))
    db.commit()
    return code


def _service(db, monkeypatch, otp_ok=True):
    service = AuthService(db)
    monkeypatch.setattr(service.otp_service, "verify", lambda email, code: otp_ok)
    return service


def _registrations(db, user_id, session_id):
    return db.query(SessionRegistration).filter(
        SessionRegistration.user_id == user_id, SessionRegistration.session_id == session_id
    ).count()


def test_a_new_guest_gets_an_account_a_registration_and_a_token(db, monkeypatch):
    session = make_session(db, now_paris() + timedelta(days=3))
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    code = _invite(db, email, session)
    result = _service(db, monkeypatch).register_guest(code, "Toto", "Invité", "123456")
    assert result is not None and result.accessToken and result.refreshToken is None
    user = db.query(User).filter(User.email == email).one()
    assert (user.role, user.status, user.first_name, user.last_name) == ("guest", "active", "Toto", "Invité")
    assert result.user.id == str(user.id) and result.user.role == "guest"
    assert _registrations(db, user.id, session.id) == 1
    assert db.query(SessionInvite).filter(SessionInvite.code == code).one().status == "used"


def test_a_known_guest_is_renamed_and_not_registered_twice(db, monkeypatch):
    session = make_session(db, now_paris() + timedelta(days=3))
    guest = make_user(db, role="guest")
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    db.commit()
    code = _invite(db, guest.email, session)
    result = _service(db, monkeypatch).register_guest(code, "Titi", "Nouveau", "123456")
    db.refresh(guest)
    assert result.user.id == str(guest.id)
    assert (guest.first_name, guest.last_name) == ("Titi", "Nouveau") and guest.last_login is not None
    assert _registrations(db, guest.id, session.id) == 1


def test_a_member_email_or_a_wrong_code_gets_nothing(db, monkeypatch):
    session = make_session(db, now_paris() + timedelta(days=3))
    member = make_user(db)
    code = _invite(db, member.email, session)
    assert _service(db, monkeypatch).register_guest(code, "A", "B", "123456") is None
    assert _service(db, monkeypatch).register_guest("inconnu", "A", "B", "123456") is None
    other = _invite(db, f"{uuid.uuid4().hex[:8]}@example.com", session)
    assert _service(db, monkeypatch, otp_ok=False).register_guest(other, "A", "B", "000000") is None
    assert db.query(SessionInvite).filter(SessionInvite.code == code).one().status == "pending"
