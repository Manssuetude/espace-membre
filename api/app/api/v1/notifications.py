"""The bell of the Espace Membre (COM-013): the member's own notifications that target the EM."""
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.notification import MarkAllRead, MarkAllReadResult, NotificationList
from app.services import notification_service

router = APIRouter()


@router.get("", response_model=NotificationList)
def list_my_notifications(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """The 20 latest notifications of the member, newest first, and how many are unread."""
    return notification_service.list_latest(db, current_user.id)


@router.post("/read", response_model=MarkAllReadResult)
def mark_all_read(payload: MarkAllRead, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """« Tout marquer comme lu »: only the notifications created up to until."""
    return MarkAllReadResult(updated=notification_service.mark_all_read(db, current_user.id, payload.until))


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(notification_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    notification_service.mark_read(db, current_user.id, notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
