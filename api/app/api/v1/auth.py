import logging
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_member_session, get_current_user
from app.schemas.auth import (
    SendOTPRequest,
    SendOTPResponse,
    VerifyOTPRequest,
    VerifyOTPResponse,
    LogoutResponse,
    UserInfo,
    SendOTPForInviteRequest,
    GuestRegisterRequest
)
from app.schemas.common import APIResponse
from app.core.exceptions import ForbiddenException
from app.services.auth_service import AccountUnavailableError, AuthService, send_otp_email_task
from app.models.member_session import MemberSession
from app.models.user import User
from app.services.member_session_service import MemberSessionService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/send-otp", response_model=APIResponse)
async def send_otp(
    data: SendOTPRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Send a login code by e-mail.
    Same answer whatever the address (EM-007); the e-mail goes out after the response,
    so the response time does not depend on the address either.
    """
    result, delivery = AuthService(db).send_otp(data.email)
    if delivery:
        background_tasks.add_task(send_otp_email_task, delivery)
    return APIResponse(
        success=True,
        data=result.model_dump(),
        message=result.message
    )


@router.post("/verify-otp", response_model=APIResponse)
async def verify_otp(
    data: VerifyOTPRequest,
    db: Session = Depends(get_db)
):
    """
    Verify a login code and return a JWT.
    401 for a wrong or expired code or a locked address; 403 with the reason for a
    right code on a suspended account or a guest whose access ended (no token).
    """
    service = AuthService(db)
    try:
        result = service.verify_otp(data.email, data.otp)
    except AccountUnavailableError as e:
        raise ForbiddenException(str(e))

    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Code OTP invalide ou expiré"
        )

    return APIResponse(
        success=True,
        data=result.model_dump(),
        message="Connexion réussie"
    )


@router.post("/logout", response_model=APIResponse)
async def logout(
    member_session: MemberSession = Depends(get_current_member_session),
    db: Session = Depends(get_db)
):
    """
    Log out this device: revokes the session of the token used (EM-008). The same
    token is refused from now on; the member's other devices stay logged in.
    """
    MemberSessionService(db).revoke(member_session)
    return APIResponse(
        success=True,
        data={"message": "Déconnexion réussie"},
        message="Déconnexion réussie"
    )


@router.get("/me", response_model=APIResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
):
    """
    Get current authenticated user information.
    """
    user_info = UserInfo(
        id=str(current_user.id),
        email=current_user.email,
        firstName=current_user.first_name,
        lastName=current_user.last_name,
        role=current_user.role,
        avatar=current_user.avatar_url
    )
    
    return APIResponse(
        success=True,
        data=user_info.model_dump()
    )


@router.post("/send-otp-invite", response_model=APIResponse)
async def send_otp_for_invite(
    data: SendOTPForInviteRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Send a login code to the address of an invite code.
    Used for guest registration flow (Public endpoint).
    """
    try:
        result, delivery = AuthService(db).send_otp_for_invite(data.code)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    if delivery:
        background_tasks.add_task(send_otp_email_task, delivery)
    return APIResponse(
        success=True,
        data=result.model_dump(),
        message=result.message
    )


@router.post("/register-guest", response_model=APIResponse)
async def register_guest(
    data: GuestRegisterRequest,
    db: Session = Depends(get_db)
):
    """
    Register a guest user using invite code and OTP (Public endpoint).
    Creates guest account and auto-registers for the session.
    """
    service = AuthService(db)
    result = service.register_guest(
        code=data.code,
        first_name=data.firstName,
        last_name=data.lastName,
        otp_code=data.otp
    )
    
    if not result:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Code d'invitation ou OTP invalide"
        )
    
    return APIResponse(
        success=True,
        data=result.model_dump(),
        message="Inscription réussie"
    )

