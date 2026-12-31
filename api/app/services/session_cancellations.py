"""Reason of a session's cancellation, given by the Espace Bureau (EB-025).

The EB stores it in bureau.session_cancellations and exposes it to em_api through the
read-only view bureau.v_annulations_seances (session_id, reason, cancelled_at), never the
table nor who cancelled. The view lists only the sessions whose public.sessions.status is
'cancelled'.

A session cancelled by the v1 admin of the EM has no row in the view: no reason is shown.
Same when the view is not there (local or test database without the EB schemas).
"""
import logging
from typing import Optional

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def cancellation_reason(db: Session, session_id) -> Optional[str]:
    """The reason the EB gave for this cancelled session, or None.

    The query runs in a savepoint: if the view is missing, the caller's transaction goes on.
    """
    try:
        with db.begin_nested():
            reason = db.execute(
                text("SELECT reason FROM bureau.v_annulations_seances WHERE session_id = :sid"),
                {"sid": str(session_id)},
            ).scalar()
    except DBAPIError:
        logger.warning("bureau.v_annulations_seances unreadable, no cancellation reason shown")
        return None
    if reason is None or not str(reason).strip():
        return None
    return reason
