"""Limit of invitations per guest (3, plus the exceptions the EB grants), read in the view
public.guest_invitation_counts, the only definition of the count (COM-004): invitations
received (session_invites not cancelled, by address), limit and remaining.
"""
import logging
from typing import Optional

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

GUEST_LIMIT_REACHED = "limite de 3 séances atteinte, voir l'Intégration"


def invitations_remaining(db: Session, email: str) -> Optional[int]:
    """Invitations a guest with this address may still receive; None if no guest has it (a
    first invitation) or the view cannot be read (logged, nothing blocked)."""
    try:
        with db.begin_nested():
            return db.execute(
                text(
                    "SELECT c.remaining FROM public.guest_invitation_counts c "
                    "JOIN public.users u ON u.id = c.guest_user_id WHERE lower(u.email) = lower(:email)"
                ),
                {"email": email},
            ).scalar()
    except DBAPIError:
        logger.warning("public.guest_invitation_counts unreadable, guest limit not checked")
        return None


def ensure_guest_can_be_invited(db: Session, email: str) -> None:
    """Raise ValueError(GUEST_LIMIT_REACHED) when the guest has no invitation left."""
    if invitations_remaining(db, email) == 0:
        raise ValueError(GUEST_LIMIT_REACHED)
