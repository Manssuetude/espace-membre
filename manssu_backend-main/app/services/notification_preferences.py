"""Who turned the email of a notification type off. Kept apart from NotificationService so the bulk
mail helper can use it without importing the service (which imports the helper)."""
from typing import Set
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.notification_types import NOTIFICATION_TYPES, is_mandatory
from app.models.notification import NotificationPreference


def email_disabled_user_ids(db: Session, type_key: str) -> Set[UUID]:
    """Always empty for a mandatory type. KeyError for an unknown type."""
    if type_key not in NOTIFICATION_TYPES:
        raise KeyError(f"Unknown notification type: {type_key}")
    if is_mandatory(type_key):
        return set()
    rows = db.query(NotificationPreference.user_id).filter(
        NotificationPreference.type == type_key, NotificationPreference.email_enabled.is_(False)
    )
    return {user_id for (user_id,) in rows}
