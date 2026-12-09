from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.services.notification_service import NotificationService

router = APIRouter()


class PreferenceRequest(BaseModel):
    emailEnabled: bool


@router.get("", response_model=APIResponse)
async def list_notifications(
    unread: bool = Query(False, description="Only the notifications not read yet"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """The logged in member's notification history, newest first, with the unread count."""
    return APIResponse(success=True, data=NotificationService(db).list(current_user, unread, page, limit))


@router.get("/preferences", response_model=APIResponse)
async def get_preferences(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Every type of notification with its label and whether its email is on for this member."""
    return APIResponse(success=True, data=NotificationService(db).preferences(current_user))


@router.put("/preferences/{type_key}", response_model=APIResponse)
async def set_preference(
    type_key: str,
    data: PreferenceRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Turn the email of one type on or off. The notification still shows in the app. Account and
    membership mails are mandatory (422)."""
    try:
        NotificationService(db).set_preference(current_user, type_key, data.emailEnabled)
    except KeyError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Type de notification inconnu")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return APIResponse(success=True, message="Préférence enregistrée")


@router.post("/read-all", response_model=APIResponse)
async def mark_all_read(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    return APIResponse(success=True, data={"updated": NotificationService(db).mark_all_read(current_user)})


@router.post("/{notification_id}/read", response_model=APIResponse)
async def mark_read(
    notification_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    if not NotificationService(db).mark_read(current_user, str(notification_id)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification introuvable")
    return APIResponse(success=True)
