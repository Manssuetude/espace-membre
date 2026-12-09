from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import Optional, Any
from app.database import get_db
from app.core.config import settings
from app.core.security import verify_token
from app.services.obligation_service import ObligationService
from app.core.exceptions import UnauthorizedException, ForbiddenException
from app.services.session_service import SessionService, GUEST_ACCESS_ENDED_MESSAGE
from app.services.token_service import TokenService

# HTTP Bearer token scheme
security = HTTPBearer()


# While the profile or the required forms are pending the API stays closed, except what the person
# needs to get out of that state: log in/out, their own profile, and the obligations themselves.
OBLIGATIONS_EXEMPT_PREFIXES = ("/api/v1/auth/", "/api/v1/obligations")
OBLIGATIONS_EXEMPT_ROUTES = {
    ("GET", "/api/v1/users/me"),
    ("PATCH", "/api/v1/users/me"),
    # Data rights never wait for the profile to be filled
    ("GET", "/api/v1/users/me/export"),
    ("POST", "/api/v1/users/me/delete"),
}


def _enforce_obligations(request: Request, user, db: Session) -> None:
    """Refuse the request (403, code OBLIGATIONS_PENDING) when the account has obligations pending.
    Guests are not concerned: they have a mini profile, not a member profile."""
    if not settings.OBLIGATIONS_GATE_ENABLED or user.role == "guest":
        return
    path = request.url.path
    if path.startswith(OBLIGATIONS_EXEMPT_PREFIXES) or (request.method, path) in OBLIGATIONS_EXEMPT_ROUTES:
        return
    pending = ObligationService(db).pending(user)
    if pending:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "OBLIGATIONS_PENDING",
                "message": "Complétez votre profil et acceptez les formulaires obligatoires pour continuer.",
                "obligations": pending,
            },
        )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Dependency to get the current authenticated user from JWT token.
    
    Raises:
        UnauthorizedException: If token is invalid or missing
    """
    token = credentials.credentials
    payload = verify_token(token)
    
    if payload is None:
        raise UnauthorizedException("Invalid authentication credentials")

    if TokenService(db).is_revoked(payload.get("jti")):
        raise UnauthorizedException("Session ended, please log in again")
    
    user_id: Optional[str] = payload.get("sub")
    email: Optional[str] = payload.get("email")
    
    if user_id is None or email is None:
        raise UnauthorizedException("Invalid token payload")
    
    # Import here to avoid circular imports
    from app.models.user import User
    
    user = db.query(User).filter(User.id == user_id).first()
    
    if user is None:
        raise UnauthorizedException("User not found")
    
    if user.status != "active":
        raise UnauthorizedException("User account is not active")
    
    # Guests lose access shortly after their last session ends
    if user.role == "guest" and not SessionService(db).guest_has_access(str(user.id)):
        raise UnauthorizedException(GUEST_ACCESS_ENDED_MESSAGE)

    _enforce_obligations(request, user, db)

    return user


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
        token = credentials.credentials
        payload = verify_token(token)
        
        if payload is None or TokenService(db).is_revoked(payload.get("jti")):
            return None
        
        user_id: Optional[str] = payload.get("sub")
        email: Optional[str] = payload.get("email")
        
        if user_id is None or email is None:
            return None
        
        # Import here to avoid circular imports
        from app.models.user import User
        
        user = db.query(User).filter(User.id == user_id).first()
        
        if user is None or user.status != "active":
            return None
        
        if user.role == "guest" and not SessionService(db).guest_has_access(str(user.id)):
            return None
        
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
