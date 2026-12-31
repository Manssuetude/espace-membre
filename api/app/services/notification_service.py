"""Notifications of the Espace Membre (COM-013): the bell, and what the EM writes for the Bureau.

The EM shows the rows whose target_app is 'em' or 'both', through the link column; the EB shows
'eb' and 'both' through link_eb. Everyone only reads and marks their own rows. No mail leaves from
here (COM-014).
"""
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, NotFoundException
from app.models.notification import Notification
from app.schemas.notification import NotificationItem, NotificationList

LATEST = 20
SHOWN_IN_EM = ("em", "both")


def is_internal_path(path: Optional[str]) -> bool:
    """A page of the app itself: starts with one slash, never //host or /\\host."""
    return bool(path) and path.startswith("/") and not path.startswith(("//", "/\\"))


def _mine_in_em(user_id: UUID):
    return (Notification.recipient_id == user_id, Notification.target_app.in_(SHOWN_IN_EM))


def list_latest(db: Session, user_id: UUID) -> NotificationList:
    rows = (
        db.query(Notification)
        .filter(*_mine_in_em(user_id))
        .order_by(Notification.created_at.desc(), Notification.id)
        .limit(LATEST)
        .all()
    )
    unread = (
        db.query(func.count(Notification.id))
        .filter(*_mine_in_em(user_id), Notification.read_at.is_(None))
        .scalar()
    )
    items = []
    for row in rows:
        item = NotificationItem.model_validate(row)
        if not is_internal_path(item.link):
            item.link = None
        items.append(item)
    return NotificationList(items=items, unread_count=unread)


def mark_read(db: Session, user_id: UUID, notification_id: UUID) -> None:
    """Marks one of the member's notifications as read. Someone else's is not found (404)."""
    row = db.query(Notification).filter(Notification.id == notification_id, *_mine_in_em(user_id)).first()
    if row is None:
        raise NotFoundException("Notification introuvable")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()


def mark_all_read(db: Session, user_id: UUID, until: datetime) -> int:
    """Marks as read the member's unread notifications created up to until."""
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    result = db.execute(
        update(Notification)
        .where(*_mine_in_em(user_id), Notification.read_at.is_(None), Notification.created_at <= until)
        .values(read_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount


def notify_bureau(
    db: Session,
    recipient_id: UUID,
    domain: str,
    kind: str,
    title: str,
    body: Optional[str] = None,
    link_eb: Optional[str] = None,
) -> Notification:
    """A notification written by the EM for someone in the Bureau: shown in the EB only, opening
    link_eb (a page of the EB). Added to the caller's transaction; the caller commits."""
    if link_eb is not None and not is_internal_path(link_eb):
        raise BadRequestException("Lien de l'Espace Bureau invalide")
    row = Notification(
        recipient_id=recipient_id,
        domain=domain,
        type=kind,
        title=title,
        body=body,
        source_app="em",
        target_app="eb",
        link_eb=link_eb,
    )
    db.add(row)
    db.flush()
    return row
