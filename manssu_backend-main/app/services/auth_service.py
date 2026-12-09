from sqlalchemy.orm import Session
from sqlalchemy import and_
import logging
from typing import Optional
from datetime import datetime, timedelta

from app.models.user import User
from app.models.otp import OTP
from app.models.session_invite import SessionInvite
from app.models.session import SessionRegistration
from app.core.config import settings
from app.core.security import generate_otp, get_otp_expiry, create_access_token, hash_otp, otp_matches
from app.schemas.auth import SendOTPResponse, VerifyOTPResponse, UserInfo
from app.services.email_service import ResendEmailService
from app.services.invite_service import InviteService
from app.services.session_service import SessionService, GUEST_ACCESS_ENDED_MESSAGE

logger = logging.getLogger(__name__)

# Wrong guesses allowed per emailed code before it is burnt
MAX_OTP_ATTEMPTS = 5
# Minimum delay between two codes sent to the same address
OTP_RESEND_COOLDOWN = timedelta(seconds=60)
OTP_EMAIL_ERROR = "Erreur lors de l'envoi de l'email. Veuillez réessayer plus tard."


class OTPRateLimited(ValueError):
    """Raised when a new code is requested too soon after the previous one."""


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.email_service = ResendEmailService()
    
    def _issue_otp(self, email: str, user_name: str) -> SendOTPResponse:
        """Create, store (hashed) and email a fresh code, replacing any pending one.

        Raises:
            OTPRateLimited: a code was already sent less than OTP_RESEND_COOLDOWN ago
            ValueError: the email could not be sent
        """
        now = datetime.utcnow()
        latest = self.db.query(OTP).filter(OTP.email == email).order_by(OTP.created_at.desc()).first()
        # A code used to log in successfully does not block the next one. A code burnt by wrong guesses still does,
        # otherwise asking for a fresh code would give five more guesses each time.
        consumed_cleanly = latest is not None and latest.used and latest.attempts < MAX_OTP_ATTEMPTS
        if latest and latest.created_at and not consumed_cleanly and now - latest.created_at < OTP_RESEND_COOLDOWN:
            raise OTPRateLimited("Un code vient d'être envoyé. Veuillez patienter une minute avant d'en demander un nouveau.")

        otp_code = generate_otp()
        expires_at = get_otp_expiry()

        self.db.query(OTP).filter(and_(OTP.email == email, OTP.used == False)).update({"used": True})
        otp = OTP(email=email, code=hash_otp(email, otp_code), expires_at=expires_at)
        self.db.add(otp)
        self.db.commit()

        try:
            sent = self.email_service.send_otp_email(to_email=email, to_name=user_name, otp_code=otp_code)
        except Exception:
            logger.error("Unexpected error sending OTP email", exc_info=True)
            sent = False

        if not sent:
            # Do not make the person wait out the cooldown for a mail that never left
            self.db.delete(otp)
            self.db.commit()
            logger.error("OTP email could not be sent")
            raise ValueError(OTP_EMAIL_ERROR)

        return SendOTPResponse(
            message="OTP envoyé avec succès",
            expiresIn=int((expires_at - datetime.utcnow()).total_seconds()),
        )

    def _consume_otp(self, email: str, otp_code: str) -> bool:
        """Check a submitted code against the pending one for this address.

        A right code is burnt (single use). A wrong one counts against MAX_OTP_ATTEMPTS and
        burns the code when the budget is spent, so brute forcing a 6 digit code is not possible.
        """
        otp = (
            self.db.query(OTP)
            .filter(and_(OTP.email == email, OTP.used == False, OTP.expires_at > datetime.utcnow()))
            .order_by(OTP.created_at.desc())
            .with_for_update()
            .first()
        )
        if not otp:
            return False

        if otp_matches(email, otp_code, otp.code):
            otp.used = True
            self.db.commit()
            return True

        otp.attempts += 1
        if otp.attempts >= MAX_OTP_ATTEMPTS:
            otp.used = True
            logger.warning("OTP burnt after %s failed attempts", otp.attempts)
        self.db.commit()
        return False

    def send_otp(self, email: str) -> SendOTPResponse:
        """
        Generate and send OTP to user's email.
        
        Args:
            email: User's email address
        
        Returns:
            SendOTPResponse with message and expiry time
        
        Raises:
            ValueError: If email is not registered
        """
        # Check if user exists
        user = self.db.query(User).filter(User.email == email).first()
        if not user:
            raise ValueError("Email non enregistré. Veuillez contacter un administrateur.")
        
        # Check if user is active
        if user.status == "left":
            raise ValueError("Ce compte n'est plus actif. Veuillez contacter un administrateur.")
        if user.status != "active":
            raise ValueError("Compte utilisateur suspendu. Veuillez contacter un administrateur.")
        
        # Guests whose last session is over can only come back through a new invite link
        if user.role == "guest" and not SessionService(self.db).guest_has_access(str(user.id)):
            raise ValueError(GUEST_ACCESS_ENDED_MESSAGE)
        
        return self._issue_otp(email, user_name=f"{user.first_name} {user.last_name}".strip() or user.email)

    def verify_otp(self, email: str, otp_code: str) -> Optional[VerifyOTPResponse]:
        """
        Verify OTP and create/update user, return JWT token.
        
        Args:
            email: User's email address
            otp_code: OTP code to verify
        
        Returns:
            VerifyOTPResponse with tokens and user info, or None if invalid
        """
        if not self._consume_otp(email, otp_code):
            return None

        # Get user (must exist since send_otp checks for it)
        user = self.db.query(User).filter(User.email == email).first()
        
        if not user:
            # This shouldn't happen if send_otp is called first, but handle it
            raise ValueError("Email non enregistré")
        
        # Update last login
        user.last_login = datetime.utcnow()
        self.db.commit()
        
        # Generate JWT token
        token_data = {
            "sub": str(user.id),
            "email": user.email,
            "role": user.role
        }
        access_token = create_access_token(token_data)
        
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
            refreshToken=None,  # Can implement refresh tokens later
            user=user_info
        )
    
    def send_otp_for_invite(self, code: str) -> SendOTPResponse:
        """
        Send OTP to email associated with an invite code.
        Used for guest registration flow.
        
        Args:
            code: Invite code
            
        Returns:
            SendOTPResponse with message and expiry time
            
        Raises:
            ValueError: If invite code is invalid or expired
        """
        # Validate invite code
        invite_service = InviteService(self.db)
        validation = invite_service.validate_invite_code(code)
        
        if not validation.valid:
            raise ValueError(validation.message or "Code d'invitation invalide")
        
        email = validation.email
        
        return self._issue_otp(email, user_name="")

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
        
        if not self._consume_otp(email, otp_code):
            return None

        # Check if user already exists (as guest)
        user = self.db.query(User).filter(User.email == email).first()
        
        if user:
            # User exists - check if they're a guest
            if user.role != "guest":
                return None  # User exists but is not a guest
            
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
                
                # Update registered count
                session.registered += 1
                self.db.commit()
        
        # Mark invite as used
        invite_service.mark_invite_used(code, str(user.id))
        
        # Generate JWT token
        token_data = {
            "sub": str(user.id),
            "email": user.email,
            "role": user.role
        }
        access_token = create_access_token(token_data)
        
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
    

