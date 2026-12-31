import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.models.user import User
from app.models.session_invite import SessionInvite
from app.models.session import SessionRegistration
from app.core.config import settings
from app.core.log_privacy import mask_email
from app.core.security import create_access_token
from app.schemas.auth import SendOTPResponse, VerifyOTPResponse, UserInfo, GuestRatingSession
from app.core.audit_context import set_audit_actor, set_audit_reason
from app.services.email_service import ResendEmailService
from app.services.invite_service import InviteService
from app.services.member_session_service import MemberSessionService
from app.services.otp_service import OTPService
from app.services.session_service import SessionService, GUEST_ACCESS_ENDED_MESSAGE

logger = logging.getLogger(__name__)

# Same answer whatever the address: known, unknown, suspended, guest whose access
# ended, over the hourly limit or locked (EM-007). It reveals nothing.
GENERIC_OTP_SENT_MESSAGE = "Si cette adresse est enregistrée, un code vous a été envoyé."
ACCOUNT_SUSPENDED_MESSAGE = "Votre compte est suspendu. Contactez l'association."


class AccountUnavailableError(Exception):
    """A correct code was given, but the account may not log in (suspended, guest
    access ended). The address is proven, so the precise reason can be shown."""


@dataclass
class OTPDelivery:
    """A code to e-mail once the response is sent (see send_otp_email_task)."""
    to_email: str
    to_name: str
    code: str


def send_otp_email_task(delivery: OTPDelivery) -> None:
    """Background task: e-mail a login code. Errors are logged, never returned to the
    caller, who already got the generic answer."""
    try:
        if not ResendEmailService().send_otp_email(
            to_email=delivery.to_email, to_name=delivery.to_name, otp_code=delivery.code
        ):
            logger.error("Login code e-mail not sent to %s", mask_email(delivery.to_email))
    except Exception:
        logger.exception("Unexpected error sending the login code e-mail to %s", mask_email(delivery.to_email))


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.otp_service = OTPService(db)

    def _generic_response(self) -> SendOTPResponse:
        return SendOTPResponse(message=GENERIC_OTP_SENT_MESSAGE, expiresIn=settings.OTP_EXPIRY_MINUTES * 60)

    def _open_session_token(self, user: User) -> str:
        """Opens a session for this device and returns a JWT that carries its id (claim
        "sid", EM-008). The JWT is refused as soon as the session ends."""
        session = MemberSessionService(self.db).open(user.id)
        return create_access_token({
            "sub": str(user.id),
            "email": user.email,
            "role": user.role,
            "sid": str(session.id),
        })

    def send_otp(self, email: str) -> tuple[SendOTPResponse, Optional[OTPDelivery]]:
        """Issue a login code. The response is the same for every address; the code is
        only e-mailed to an existing account (suspended accounts and guests whose access
        ended included: they learn why after giving the right code)."""
        code = self.otp_service.issue(email)
        user = self.db.query(User).filter(User.email == email).first()
        delivery = None
        if code and user:
            name = f"{user.first_name or ''} {user.last_name or ''}".strip() or user.email
            delivery = OTPDelivery(to_email=email, to_name=name, code=code)
        return self._generic_response(), delivery

    def verify_otp(self, email: str, otp_code: str) -> Optional[VerifyOTPResponse]:
        """Check a login code and return a JWT, or None if the code is wrong, expired
        or the address locked. Raises AccountUnavailableError for a right code on a
        suspended account or a guest whose access ended (no token then)."""
        if not self.otp_service.verify(email, otp_code):
            return None

        user = self.db.query(User).filter(User.email == email).first()
        if not user:
            return None
        if user.status != "active":
            raise AccountUnavailableError(ACCOUNT_SUSPENDED_MESSAGE)
        rating_session = None
        if user.role == "guest" and not SessionService(self.db).guest_has_access(str(user.id)):
            # EM-023: after their session, a guest still logs in for one thing only,
            # giving their opinion during the following week.
            to_rate = SessionService(self.db).guest_rating_sessions(str(user.id))
            if not to_rate:
                raise AccountUnavailableError(GUEST_ACCESS_ENDED_MESSAGE)
            rating_session = GuestRatingSession(id=str(to_rate[0].id), title=to_rate[0].title)

        # EM-084: the login is signed with the member who logs in.
        set_audit_actor(self.db, user.id)
        set_audit_reason(self.db, "Connexion par code")
        user.last_login = datetime.utcnow()
        self.db.commit()

        access_token = self._open_session_token(user)
        user_info = UserInfo(
            id=str(user.id),
            email=user.email,
            firstName=user.first_name,
            lastName=user.last_name,
            role=user.role,
            avatar=user.avatar_url
        )
        return VerifyOTPResponse(
            accessToken=access_token,
            refreshToken=None,  # Can implement refresh tokens later
            user=user_info,
            guestRatingSession=rating_session,
        )

    def send_otp_for_invite(self, code: str) -> tuple[SendOTPResponse, Optional[OTPDelivery]]:
        """Issue a login code for the address of an invite (guest registration).

        Raises:
            ValueError: If invite code is invalid or expired
        """
        validation = InviteService(self.db).validate_invite_code(code)
        if not validation.valid:
            raise ValueError(validation.message or "Code d'invitation invalide")

        email = validation.email
        otp_code = self.otp_service.issue(email)
        delivery = OTPDelivery(to_email=email, to_name="", code=otp_code) if otp_code else None
        return self._generic_response(), delivery

    def _guest_account(self, email: str, first_name: str, last_name: str) -> Optional[User]:
        """The guest's account, created or renamed; None when the address is not a guest's."""
        # Check if user already exists (as guest)
        user = self.db.query(User).filter(User.email == email).first()
        
        if user:
            # User exists - check if they're a guest
            if user.role != "guest":
                return None
            
            set_audit_actor(self.db, user.id)
            # Update guest info
            user.first_name = first_name
            user.last_name = last_name
            user.last_login = datetime.utcnow()
        else:
            # Create new guest user
            user = User(
                email=email,
                first_name=first_name,
                last_name=last_name,
                role="guest",
                status="active",
                password_hash=None  # No password for guests
            )
            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)
            set_audit_actor(self.db, user.id)
        return user

    def _register_guest_to_session(self, session_id, user: User) -> None:
        """Registers the guest to the invitation's session, once."""
        # Auto-register for session
        from app.models.session import Session
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if session:
            # Check if already registered
            existing_reg = self.db.query(SessionRegistration).filter(
                and_(
                    SessionRegistration.session_id == session_id,
                    SessionRegistration.user_id == str(user.id)
                )
            ).first()
            
            if not existing_reg:
                registration = SessionRegistration(
                    session_id=session_id,
                    user_id=str(user.id)
                )
                self.db.add(registration)
                # No sessions.registered counter: registrations are counted at read time.
                self.db.commit()

    def register_guest(self, code: str, first_name: str, last_name: str, otp_code: str) -> Optional[VerifyOTPResponse]:
        """
        Register a guest user using invite code and OTP.
        
        Args:
            code: Invite code
            first_name: Guest's first name
            last_name: Guest's last name
            otp_code: OTP code to verify
            
        Returns:
            VerifyOTPResponse with tokens and user info, or None if invalid
        """
        # Validate invite code
        invite_service = InviteService(self.db)
        validation = invite_service.validate_invite_code(code)
        
        if not validation.valid:
            return None
        
        email = validation.email
        session_id = validation.sessionId
        
        if not self.otp_service.verify(email, otp_code):
            return None

        # EM-084: written by the guest who registers (author known once the account exists).
        set_audit_reason(self.db, "Inscription d'un invité par invitation")

        user = self._guest_account(email, first_name, last_name)
        if user is None:
            return None  # User exists but is not a guest
        self._register_guest_to_session(session_id, user)

        # Mark invite as used
        invite_service.mark_invite_used(code, str(user.id))
        
        # Generate JWT token, bound to a new session (EM-008)
        access_token = self._open_session_token(user)
        
        # Create user info
        user_info = UserInfo(
            id=str(user.id),
            email=user.email,
            firstName=user.first_name,
            lastName=user.last_name,
            role=user.role,
            avatar=user.avatar_url
        )
        
        return VerifyOTPResponse(
            accessToken=access_token,
            refreshToken=None,
            user=user_info
        )
    

