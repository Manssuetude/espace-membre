"""Routes of the alerts and of the due reminders (EM-087), mounted by app/api/v1/library/__init__.py."""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.services.library_service import LibraryService
from app.api.v1.library.access import _ensure_library_member

router = APIRouter()


@router.get("/notifications", response_model=APIResponse)
async def get_library_notifications(
    unreadOnly: bool = Query(False, description="Return only unread notifications"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    result = service.get_notifications(
        user_id=str(current_user.id),
        unread_only=unreadOnly,
        page=page,
        limit=limit,
    )
    return APIResponse(success=True, data=result.model_dump())


@router.post("/notifications/{notification_id}/read", response_model=APIResponse)
async def mark_library_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        notification = service.mark_notification_read(
            notification_id=notification_id,
            user_id=str(current_user.id),
            actor_role=current_user.role,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    if not notification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    return APIResponse(
        success=True,
        data=notification.model_dump(),
        message="Notification marked as read",
    )


@router.post("/loans/reminders/due", response_model=APIResponse)
async def trigger_due_reminders(
    daysBefore: int = Query(3, ge=0, le=30),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if current_user.role not in ["admin", "super_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    service = LibraryService(db)
    try:
        result = service.send_due_reminders(days_before=daysBefore)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return APIResponse(
        success=True,
        data=result,
        message="Due reminders generated successfully",
    )
