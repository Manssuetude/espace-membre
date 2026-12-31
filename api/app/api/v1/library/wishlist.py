"""Routes of the wishlist (EM-087), mounted by app/api/v1/library/__init__.py."""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.library import (
    CreateWishlistItemRequest,
    UpdateWishlistItemRequest,
)
from app.schemas.common import APIResponse
from app.services.library_service import LibraryService
from app.api.v1.library.access import _ensure_library_member

router = APIRouter()


@router.get("/wishlist/me", response_model=APIResponse)
async def get_my_wishlist(
    activeOnly: bool = Query(False, description="Return only active wishlist items"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    items = service.get_my_wishlist(str(current_user.id), active_only=activeOnly)
    return APIResponse(success=True, data=[item.model_dump() for item in items])


@router.post("/wishlist", response_model=APIResponse)
async def create_wishlist_item(
    data: CreateWishlistItemRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    item = service.create_wishlist_item(str(current_user.id), data)
    return APIResponse(
        success=True,
        data=item.model_dump(),
        message="Wishlist item created successfully",
    )


@router.patch("/wishlist/{item_id}", response_model=APIResponse)
async def update_wishlist_item(
    item_id: str,
    data: UpdateWishlistItemRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        item = service.update_wishlist_item(
            item_id=item_id,
            user_id=str(current_user.id),
            data=data,
            actor_role=current_user.role,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))

    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wishlist item not found",
        )
    return APIResponse(
        success=True,
        data=item.model_dump(),
        message="Wishlist item updated successfully",
    )


@router.delete("/wishlist/{item_id}", response_model=APIResponse)
async def delete_wishlist_item(
    item_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        success = service.delete_wishlist_item(
            item_id=item_id,
            user_id=str(current_user.id),
            actor_role=current_user.role,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wishlist item not found",
        )
    return APIResponse(success=True, message="Wishlist item deleted successfully")
