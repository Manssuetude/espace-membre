from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.theme import CreateThemeRequest
from app.schemas.common import APIResponse
from app.services.theme_service import ThemeService

# Member side of the themes only: the window, the proposals and the decisions are run in the
# Espace Bureau since EM-026 (theme_proposal_windows, themes.status, theme votes).
router = APIRouter()


@router.get("/window/status", response_model=APIResponse)
async def get_window_status(
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Get current theme proposal window status (Authenticated users only).
    Includes the current user's theme proposals for the active window.
    """
    service = ThemeService(db)
    result = service.get_window_status(user_id=str(current_user.id))
    
    return APIResponse(
        success=True,
        data=result.model_dump()
    )


@router.get("", response_model=APIResponse)
async def get_themes(
    status: Optional[str] = Query("all", description="Filter by status: all, pending, approved, rejected, current"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Get all themes with filtering and pagination (Authenticated users only).
    """
    service = ThemeService(db)
    result = service.get_themes(status=status, page=page, limit=limit)
    
    return APIResponse(
        success=True,
        data=result.model_dump()
    )


@router.get("/{theme_id}", response_model=APIResponse)
async def get_theme(
    theme_id: str,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Get theme by ID (Authenticated users only).
    """
    service = ThemeService(db)
    theme = service.get_theme_by_id(theme_id)
    
    if not theme:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Theme not found"
        )
    
    return APIResponse(
        success=True,
        data=theme.model_dump()
    )


@router.post("", response_model=APIResponse)
async def create_theme(
    data: CreateThemeRequest,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Create a theme proposal (Member - only when window is open).
    Guests cannot propose themes.
    """
    # Check if user is a guest
    if current_user.role == "guest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Les invités ne peuvent pas proposer de thèmes"
        )
    
    service = ThemeService(db)
    theme = service.create_theme(data, str(current_user.id))
    
    if not theme:
        # Check if window is closed or limit reached
        window_status = service.get_window_status()
        if not window_status.isOpen:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La fenêtre de propositions est actuellement fermée"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Limite de propositions atteinte pour cette fenêtre"
            )
    
    return APIResponse(
        success=True,
        data=theme.model_dump(),
        message="Thème proposé avec succès"
    )

