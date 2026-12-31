"""Who was present at a session (EM-017): public.session_attendances is the source of truth,
written by the QR scan of the EM (qr) and by the EB (manual, on_site).

session_registrations.attended is the v1 flag, copied into session_attendances at the MEP; the
EM no longer reads it. The v1 admin still writes it (set_attendance), without effect on the reads.
"""
from typing import Iterable, Set, Tuple

from sqlalchemy import and_, exists, select, tuple_
from sqlalchemy.orm import Session

from app.models.attendance import SessionAttendance
from app.models.session import SessionRegistration


def registration_is_present():
    """SQL clause, for a query on session_registrations: the registered person was present."""
    return exists(
        select(SessionAttendance.id).where(
            and_(
                SessionAttendance.session_id == SessionRegistration.session_id,
                SessionAttendance.user_id == SessionRegistration.user_id,
            )
        )
    )


def present_pairs(db: Session, pairs: Iterable[Tuple]) -> Set[Tuple[str, str]]:
    """Of the (session_id, user_id) pairs given, those that have an attendance (as strings)."""
    pairs = list({(str(s), str(u)) for s, u in pairs})
    if not pairs:
        return set()
    rows = db.query(SessionAttendance.session_id, SessionAttendance.user_id).filter(
        tuple_(SessionAttendance.session_id, SessionAttendance.user_id).in_(pairs)
    ).all()
    return {(str(s), str(u)) for s, u in rows}


def is_present(db: Session, session_id, user_id) -> bool:
    return db.query(SessionAttendance.id).filter(
        SessionAttendance.session_id == session_id, SessionAttendance.user_id == user_id
    ).first() is not None
