from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import date

from app.database import get_db
from app.dependencies import get_current_user, get_current_user_for_rating
from app.schemas.session import RateSessionRequest
from app.schemas.common import APIResponse
from app.services.session_service import RegistrationRefused, SessionService
from app.core.exceptions import ForbiddenException

router = APIRouter()


@router.get("", response_model=APIResponse)
async def get_sessions(
    status: Optional[str] = Query("all", description="Filter by status: all, upcoming, ongoing, completed, cancelled"),
    theme: Optional[str] = Query(None, description="Filter by theme"),
    search: Optional[str] = Query(None, description="Search in title/theme"),
    dateFrom: Optional[date] = Query(None, description="Filter sessions from this date onwards (YYYY-MM-DD)"),
    dateTo: Optional[date] = Query(None, description="Filter sessions up to this date (YYYY-MM-DD)"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Get all sessions with filtering and pagination.
    Requires authentication. Guests only see the sessions they were invited to.
    
    Time filtering:
    - dateFrom: Filter sessions from this date onwards
    - dateTo: Filter sessions up to this date
    - Both can be used together to filter by date range
    """
    service = SessionService(db)
    user_id = str(current_user.id) if current_user else None
    result = service.get_sessions(
        status=status,
        theme=theme,
        search=search,
        date_from=dateFrom,
        date_to=dateTo,
        page=page,
        limit=limit,
        user_id=user_id
    )
    
    return APIResponse(
        success=True,
        data=result.model_dump()
    )


@router.get("/{session_id}", response_model=APIResponse)
async def get_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Get session by ID with details (work groups, polls, resources).
    Requires authentication. Guests can only access the sessions they were invited to.
    If user is authenticated, includes isRegistered field.
    If user is admin, includes ratings information.
    """
    service = SessionService(db)
    user_id = str(current_user.id) if current_user else None
    is_admin = current_user and current_user.role in ["admin", "super_admin"] if current_user else False
    
    session = service.get_session_by_id(session_id, include_details=True, user_id=user_id, include_ratings=is_admin)
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )
    
    return APIResponse(
        success=True,
        data=session.model_dump()
    )


@router.post("/{session_id}/register", response_model=APIResponse)
async def register_for_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Register for a session.
    Guests cannot self-register: they get access to a session through an invite only.
    """
    if current_user.role == "guest":
        raise ForbiddenException("Les invités ne peuvent pas s'inscrire eux-mêmes à une séance")
    
    try:
        SessionService(db).register_for_session(session_id, str(current_user.id))
    except RegistrationRefused as refused:
        raise HTTPException(status_code=refused.status_code, detail=refused.message)
    
    return APIResponse(
        success=True,
        message="Inscription réussie"
    )


@router.delete("/{session_id}/register", response_model=APIResponse)
async def unregister_from_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Unregister from a session.
    """
    try:
        SessionService(db).unregister_from_session(session_id, str(current_user.id))
    except RegistrationRefused as refused:
        raise HTTPException(status_code=refused.status_code, detail=refused.message)
    
    return APIResponse(
        success=True,
        message="Désinscription réussie"
    )


@router.post("/{session_id}/rate", response_model=APIResponse)
async def rate_session(
    session_id: str,
    data: RateSessionRequest,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user_for_rating)  # EM-023: guests too, for a week
):
    """
    Give one's opinion on a session (EM-020): optional, anonymous, once.
    Requirements:
    - User must have been marked as attended
    - Session must be over, and ended less than a week ago (never a cancelled one)
    """
    try:
        SessionService(db).rate_session(
            session_id=session_id,
            user_id=str(current_user.id),
            rating=data.rating,
            comment=data.comment,
        )
    except RegistrationRefused as refused:
        raise HTTPException(status_code=refused.status_code, detail=refused.message)

    return APIResponse(
        success=True,
        message="Note enregistrée avec succès"
    )


@router.get("/{session_id}/groups", response_model=APIResponse)
async def get_session_groups(
    session_id: str,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Get work groups for a session. Authenticated only (EM-009): the groups list
    members by name and photo, which only members may see.
    """
    if current_user.role == "guest":
        raise ForbiddenException("Espace réservé aux membres")
    service = SessionService(db)
    groups = service.get_session_groups(session_id)
    
    return APIResponse(
        success=True,
        data=groups
    )


