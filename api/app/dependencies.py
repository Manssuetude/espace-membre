from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import Optional, Any
from app.database import get_db
from app.core.audit_context import set_audit_actor
from app.core.security import verify_token
from app.core.exceptions import UnauthorizedException, ForbiddenException
from app.services.session_service import SessionService, GUEST_ACCESS_ENDED_MESSAGE

# HTTP Bearer token scheme
security = HTTPBearer()


SESSION_ENDED_MESSAGE = "Session expirée. Reconnectez-vous."


def _authenticate(token: str, db: Session, rating_only_guest: bool = False):
    """(user, member session) for a JWT, or raises UnauthorizedException.

    Since EM-008 a JWT is only valid with an open session (claim "sid"): a token
    without sid (issued before EM-008), or whose session was revoked (logout,
    suspension), expired or stayed idle too long, is refused.

    rating_only_guest (EM-023): a guest whose sessions are over passes too while they
    still have an opinion to give. Only the rating route asks for it.
    """
    payload = verify_token(token)
    if payload is None:
        raise UnauthorizedException("Invalid authentication credentials")

    user_id: Optional[str] = payload.get("sub")
    email: Optional[str] = payload.get("email")
    if user_id is None or email is None:
        raise UnauthorizedException("Invalid token payload")

    # Import here to avoid circular imports
    from app.models.user import User
    from app.services.member_session_service import MemberSessionService

    sessions = MemberSessionService(db)
    member_session = sessions.check(payload.get("sid"), user_id)
    if member_session is None:
        raise UnauthorizedException(SESSION_ENDED_MESSAGE)

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise UnauthorizedException("User not found")

    if user.status != "active":
        # Suspended outside the EM (the EB writes users.status in v2): close the
        # member's sessions at their first request, so a later reactivation does
        # not bring them back.
        sessions.revoke_all_for_user(user.id)
        raise UnauthorizedException("User account is not active")

    # Guests lose access at the end of their last session (EM-023), except on the
    # rating route during the week after a session they attended.
    if user.role == "guest":
        guests = SessionService(db)
        if not guests.guest_has_access(str(user.id)) and not (
            rating_only_guest and guests.guest_can_rate(str(user.id))
        ):
            raise UnauthorizedException(GUEST_ACCESS_ENDED_MESSAGE)

    # EM-084: the writes of this request are signed with the connected user.
    set_audit_actor(db, user.id)
    return user, member_session


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Dependency to get the current authenticated user from JWT token.

    Raises:
        UnauthorizedException: If token is invalid or missing, or its session ended
    """
    user, _ = _authenticate(credentials.credentials, db)
    return user


def get_current_user_for_rating(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """get_current_user for the rating route only (POST /sessions/{id}/rate): also lets
    in a guest who may still give their opinion (EM-023). Never use it elsewhere."""
    user, _ = _authenticate(credentials.credentials, db, rating_only_guest=True)
    return user


def get_current_member_session(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """The open session (public.member_sessions) of the JWT used (EM-008). For logout."""
    _, member_session = _authenticate(credentials.credentials, db)
    return member_session


def get_current_admin(
    current_user = Depends(get_current_user)
):
    """
    Dependency to ensure the current user is an admin.
    
    Raises:
        ForbiddenException: If user is not an admin
    """
    if current_user.role not in ["admin", "super_admin"]:
        raise ForbiddenException("Admin access required")
    
    return current_user


def get_current_super_admin(
    current_user = Depends(get_current_user)
):
    """
    Dependency to ensure the current user is a super admin.
    
    Raises:
        ForbiddenException: If user is not a super admin
    """
    if current_user.role != "super_admin":
        raise ForbiddenException("Super admin access required")
    
    return current_user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False)),
    db: Session = Depends(get_db)
) -> Optional[Any]:
    """
    Optional dependency to get the current authenticated user from JWT token.
    Returns None if no token is provided or token is invalid.
    
    Returns:
        User object if authenticated, None otherwise
    """
    if credentials is None:
        return None
    
    try:
        user, _ = _authenticate(credentials.credentials, db)
        return user
    except Exception:
        return None



def block_guests(
    current_user = Depends(get_optional_user)
):
    """
    Dependency that keeps guests out of the member area.
    Guests may only use auth, their own profile (/users/me) and the sessions they were invited to.
    Public endpoints keep working: requests without a user (or with an expired guest) pass through,
    and the route's own auth dependency decides.
    """
    if current_user is not None and current_user.role == "guest":
        raise ForbiddenException("Espace réservé aux membres")
