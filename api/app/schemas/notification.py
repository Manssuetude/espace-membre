"""The bell of the Espace Membre (COM-013): the latest notifications that target the EM."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class NotificationItem(_Camel):
    """A notification of the bell. link is a page of the EM, empty when there is none to open."""

    id: UUID
    domain: str
    type: str
    title: str
    body: Optional[str] = None
    link: Optional[str] = None
    read_at: Optional[datetime] = None
    created_at: datetime


class NotificationList(_Camel):
    items: List[NotificationItem]
    unread_count: int


class MarkAllRead(_Camel):
    """Marks as read the notifications created up to until (the newest one shown), so that one
    arriving in the meantime stays unread."""

    until: datetime


class MarkAllReadResult(_Camel):
    updated: int
