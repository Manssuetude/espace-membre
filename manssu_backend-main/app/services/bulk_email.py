"""Bulk emails sent outside the request path.

Sending one mail per member from inside a request makes the admin wait for every HTTP call
to the mail provider. Callers hand the work to FastAPI's BackgroundTasks instead: the response
goes out first and the mails follow.

Recipients are captured as plain values before scheduling, so the background job never touches
the database session of the finished request.
"""
import logging
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.models.user import User
from app.services.notification_preferences import email_disabled_user_ids

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Recipient:
    email: str
    name: str


@dataclass(frozen=True)
class BulkResult:
    sent: int
    failed: int


def active_member_recipients(db: Session, notification_type: Optional[str] = None) -> List[Recipient]:
    """Every active account except guests, the audience of association wide announcements. With a
    notification type, the members who turned its email off are left out."""
    users = db.query(User).filter(User.status == "active", User.role != "guest").all()
    if notification_type is not None:
        opted_out = email_disabled_user_ids(db, notification_type)
        users = [u for u in users if u.id not in opted_out]
    return [Recipient(u.email, f"{u.first_name} {u.last_name}".strip() or u.email) for u in users]


def deliver_each(send: Callable[..., bool], recipients: Iterable[Recipient], **common) -> BulkResult:
    """Call send(to_email=..., to_name=..., **common) once per recipient.

    A failure (exception or falsy return) is logged and counted, never raised: the remaining
    recipients must still get their mail."""
    sent = failed = 0
    for recipient in recipients:
        try:
            ok = send(to_email=recipient.email, to_name=recipient.name, **common)
        except Exception:
            logger.error("Bulk email to %s raised", recipient.email, exc_info=True)
            ok = False
        if ok:
            sent += 1
        else:
            failed += 1
    if failed:
        logger.warning("Bulk email finished: %s sent, %s failed", sent, failed)
    else:
        logger.info("Bulk email finished: %s sent", sent)
    return BulkResult(sent=sent, failed=failed)


def dispatch_bulk(
    background_tasks: Optional[BackgroundTasks],
    send: Callable[..., bool],
    recipients: Iterable[Recipient],
    **common,
) -> None:
    """Schedule the mails after the response, or send them inline when there is no request
    to defer to (scripts, cron jobs)."""
    recipients = list(recipients)
    if background_tasks is None:
        deliver_each(send, recipients, **common)
    else:
        background_tasks.add_task(deliver_each, send, recipients, **common)
