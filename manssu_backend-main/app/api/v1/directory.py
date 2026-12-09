from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.permissions import admin_or_commission_leader
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.services.directory_service import DirectoryService

router = APIRouter()


@router.get("", response_model=APIResponse)
async def list_directory(
    search: Optional[str] = Query(None, description="Name or job"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    The member directory: one card per active member, alphabetical. Each card only shows the fields
    its owner opened to the reader (see the profile visibility settings); guests are not listed.
    """
    return APIResponse(success=True, data=DirectoryService(db).list_cards(current_user, search, page, limit))


@router.get("/skills", response_model=APIResponse)
async def search_skills(
    search: Optional[str] = Query(None, description="A skill, e.g. photographie"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(admin_or_commission_leader),
):
    """
    Skills directory: members who listed skills matching the search. For commission leaders and
    admins; members who made their skills private are not found.
    """
    return APIResponse(success=True, data=DirectoryService(db).search_skills(current_user, search, page, limit))


@router.get("/{user_id}", response_model=APIResponse)
async def get_card(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """One member's card, with the same visibility rules as the list."""
    card = DirectoryService(db).get_card(current_user, str(user_id))
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membre introuvable")
    return APIResponse(success=True, data=card)
