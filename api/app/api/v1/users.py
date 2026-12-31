from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.dependencies import get_current_user, block_guests
from app.schemas.user import DirectoryVisibilityUpdate, MyProfileUpdate
from app.schemas.common import APIResponse
from app.services.user_service import UserService
from app.models.user import User

router = APIRouter()


@router.get("/me", response_model=APIResponse)
async def get_my_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get current user's full profile information.
    Note: Does not include history data for performance. Use /users/{id} endpoint for history.
    """
    service = UserService(db)
    # Use the already-loaded current_user object and skip history for performance
    # This avoids re-querying the user and loading expensive history data
    user = service.get_user_by_id(str(current_user.id), include_history=False, user=current_user)
    
    return APIResponse(
        success=True,
        data=user.model_dump()
    )


@router.patch("/me", response_model=APIResponse)
async def update_my_profile(
    data: MyProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update current user's own profile (EM-013).
    Users can only update: firstName, lastName, phone, address, postalCode, city, bio, avatar.
    Other keys (email, role, status...) are ignored; only the keys sent are changed.
    """
    user = UserService(db).update_own_profile(current_user, data)
    return APIResponse(
        success=True,
        data=user.model_dump(),
        message="Profil mis à jour avec succès"
    )


@router.patch("/me/directory-visibility", response_model=APIResponse, dependencies=[Depends(block_guests)])
async def update_my_directory_visibility(
    data: DirectoryVisibilityUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Choose what the directory shows of me, field by field (EM-014): phone, personal_email,
    city, birth_date, job_title, links, cv_url. Hidden by default. Name, photo, bio, date of
    arrival and commissions are always shown; address, postal code and emergency contact
    never. No key lets a member leave the directory.
    """
    visibility = UserService(db).update_directory_visibility(current_user, data)
    return APIResponse(
        success=True,
        data={"directoryVisibility": visibility},
        message="Visibilité dans l'annuaire mise à jour"
    )


@router.get("", response_model=APIResponse, dependencies=[Depends(block_guests)])
async def get_users(
    status: Optional[str] = Query("all", description="Ignored since EM-026: active members only"),
    search: Optional[str] = Query(None, description="Search in first or last name"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    The directory the members read: active members only, public profiles (EM-009, EM-014).
    The status filter is ignored since the v1 admin of the members left the EM (EM-026):
    the Espace Bureau lists, opens and suspends the members (EB-020 to EB-022).
    """
    result = UserService(db).get_users(search=search, page=page, limit=limit)
    
    return APIResponse(
        success=True,
        data=result
    )

