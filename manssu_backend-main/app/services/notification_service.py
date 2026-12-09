"""Notification center: history shown in the app, and the mail choices of each member.

Every announcement to members goes through here so the choices are honoured everywhere:
  - `announce_to_members` for the same message to all members (polls, séances, themes...): records the
    in-app notification for everybody and returns only those who want the email, for `dispatch_bulk`.
  - `NotificationService.notify` for one person.
A member who turned a type off still sees it in the app; mandatory types (account, membership) are always mailed."""
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
from uuid import UUID

from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from app.core.notification_types import NOTIFICATION_TYPES, is_mandatory
from app.models.notification import Notification, NotificationPreference
from app.models.user import User
from app.services.bulk_email import Recipient
from app.services.email_service import ResendEmailService
from app.services.notification_preferences import email_disabled_user_ids

RETENTION_DAYS = 180


def _check(type_key: str) -> None:
    if type_key not in NOTIFICATION_TYPES:
        raise KeyError(f"Unknown notification type: {type_key}")


def _full_name(user: User) -> str:
    return f"{user.first_name} {user.last_name}".strip() or user.email


def announce_to_members(
    db: Session, type_key: str, title: str, message: str, link: Optional[str] = None
) -> List[Recipient]:
    """Record the notification for every active member and return who must also get the email."""
    _check(type_key)
    members = db.query(User).filter(User.status == "active", User.role != "guest").all()
    opted_out = NotificationService(db).email_disabled_user_ids(type_key)
    db.add_all(Notification(user_id=m.id, type=type_key, title=title, body=message, link=link) for m in members)
    db.commit()
    return [Recipient(m.email, _full_name(m)) for m in members if m.id not in opted_out]


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    # --- preferences -----------------------------------------------------------------------------------

    def email_disabled_user_ids(self, type_key: str) -> Set[UUID]:
        """Who turned the email of this type off. Always empty for a mandatory type."""
        return email_disabled_user_ids(self.db, type_key)

    def email_enabled(self, user: User, type_key: str) -> bool:
        return user.id not in self.email_disabled_user_ids(type_key)

    def preferences(self, user: User) -> List[dict]:
        chosen: Dict[str, bool] = {
            pref.type: pref.email_enabled
            for pref in self.db.query(NotificationPreference).filter(NotificationPreference.user_id == user.id)
        }
        return [
            {
                "type": key,
                "label": meta["label"],
                "description": meta["description"],
                "category": meta["category"],
                "mandatory": meta["mandatory"],
                "emailEnabled": True if meta["mandatory"] else chosen.get(key, True),
            }
            for key, meta in NOTIFICATION_TYPES.items()
        ]

    def set_preference(self, user: User, type_key: str, email_enabled: bool) -> None:
        """Raises KeyError for an unknown type and ValueError for a mandatory one."""
        _check(type_key)
        if is_mandatory(type_key):
            raise ValueError("Ces e-mails ne peuvent pas être désactivés")
        pref = (
            self.db.query(NotificationPreference)
            .filter(NotificationPreference.user_id == user.id, NotificationPreference.type == type_key)
            .first()
        )
        if pref is None:
            self.db.add(NotificationPreference(user_id=user.id, type=type_key, email_enabled=email_enabled))
        else:
            pref.email_enabled = email_enabled
        self.db.commit()

    # --- sending to one person -----------------------------------------------------------------------------

    def notify(
        self,
        user: User,
        type_key: str,
        title: str,
        message: str,
        link: Optional[str] = None,
        action_text: Optional[str] = None,
        action_url: Optional[str] = None,
    ) -> bool:
        """Record the notification and mail the person when their choices allow it. True if a mail left."""
        _check(type_key)
        self.db.add(Notification(user_id=user.id, type=type_key, title=title, body=message, link=link))
        self.db.commit()
        if not self.email_enabled(user, type_key):
            return False
        return bool(
            ResendEmailService().send_notification_email(
                to_email=user.email,
                to_name=_full_name(user),
                subject=title,
                title=title,
                message=message,
                action_text=action_text,
                action_url=action_url,
                tags=[type_key, "notification"],
            )
        )

    # --- reading the history ----------------------------------------------------------------------------------

    def list(self, user: User, unread_only: bool, page: int, limit: int) -> dict:
        query = self.db.query(Notification).filter(Notification.user_id == user.id)
        if unread_only:
            query = query.filter(Notification.read_at.is_(None))
        total = query.count()
        rows = query.order_by(Notification.created_at.desc(), Notification.id).offset((page - 1) * limit).limit(limit).all()
        unread = (
            self.db.query(func.count(Notification.id))
            .filter(Notification.user_id == user.id, Notification.read_at.is_(None))
            .scalar()
        )
        return {
            "data": [
                {
                    "id": str(n.id),
                    "type": n.type,
                    "title": n.title,
                    "body": n.body,
                    "link": n.link,
                    "createdAt": n.created_at.isoformat(),
                    "read": n.read_at is not None,
                }
                for n in rows
            ],
            "total": total,
            "page": page,
            "limit": limit,
            "totalPages": (total + limit - 1) // limit,
            "unreadCount": unread,
        }

    def mark_read(self, user: User, notification_id: str) -> bool:
        """False when the notification does not exist or is not this person's."""
        row = (
            self.db.query(Notification)
            .filter(Notification.id == notification_id, Notification.user_id == user.id)
            .first()
        )
        if row is None:
            return False
        if row.read_at is None:
            row.read_at = datetime.utcnow()
            self.db.commit()
        return True

    def mark_all_read(self, user: User) -> int:
        updated = (
            self.db.query(Notification)
            .filter(Notification.user_id == user.id, Notification.read_at.is_(None))
            .update({"read_at": datetime.utcnow()}, synchronize_session=False)
        )
        self.db.commit()
        return updated

    # --- housekeeping -------------------------------------------------------------------------------------------

    def purge_old(self, now: Optional[datetime] = None) -> int:
        """Delete read notifications older than RETENTION_DAYS. Unread ones are kept."""
        cutoff = (now or datetime.utcnow()) - timedelta(days=RETENTION_DAYS)
        result = self.db.execute(
            delete(Notification).where(Notification.read_at.isnot(None), Notification.created_at < cutoff)
        )
        self.db.commit()
        return result.rowcount
