"""Presence by QR code.

The Secretary or an admin opens a scan window for a séance; members and invited guests scan the
code, log in, and their presence is recorded. The window closes by itself one hour after it
opened: that is checked at every scan, so no scheduled job is needed.
"""
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.attendance import Attendance, AttendanceScanSession
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.user import User
from app.services.audit_service import AuditAction, AuditService

SCAN_WINDOW = timedelta(hours=1)


@dataclass(frozen=True)
class ScanResult:
    session_title: str
    already_recorded: bool


class AttendanceService:
    class SessionNotFound(Exception):
        """No séance with this id."""

    class ScanNotFound(Exception):
        """No scan window has this code."""

    class ScanClosed(Exception):
        """The scan window was closed or its hour is over."""

    class NotInvited(Exception):
        """A guest scanned the code of a séance they are not invited to."""

    def __init__(self, db: Session):
        self.db = db

    # --- scan windows ------------------------------------------------------------------------------

    @staticmethod
    def is_active(scan_session: AttendanceScanSession, now: datetime) -> bool:
        return scan_session.closed_at is None and now < scan_session.opened_at + SCAN_WINDOW

    def get_active(self, session_id: str, now: Optional[datetime] = None) -> Optional[AttendanceScanSession]:
        now = now or datetime.utcnow()
        latest = (
            self.db.query(AttendanceScanSession)
            .filter(AttendanceScanSession.session_id == session_id, AttendanceScanSession.closed_at.is_(None))
            .order_by(AttendanceScanSession.opened_at.desc())
            .first()
        )
        return latest if latest and self.is_active(latest, now) else None

    def open_scan_session(
        self, session_id: str, actor: User, now: Optional[datetime] = None
    ) -> AttendanceScanSession:
        """Open a scan window, or return the one already open (so a page refresh keeps the same code).
        Closing then opening again gives a new code."""
        now = now or datetime.utcnow()
        session = self.db.query(SessionModel).filter(SessionModel.id == session_id).first()
        if not session:
            raise self.SessionNotFound(session_id)

        active = self.get_active(session_id, now)
        if active:
            return active

        # A window whose hour ran out is still flagged open in the table: close it on record
        for stale in self.db.query(AttendanceScanSession).filter(
            AttendanceScanSession.session_id == session_id, AttendanceScanSession.closed_at.is_(None)
        ):
            stale.closed_at = stale.opened_at + SCAN_WINDOW

        scan_session = AttendanceScanSession(
            session_id=session.id,
            code=secrets.token_urlsafe(24),
            opened_at=now,
            opened_by=actor.id,
        )
        self.db.add(scan_session)
        AuditService(self.db).record(
            actor, AuditAction.ATTENDANCE_SCAN_OPENED, "session", str(session.id), target_label=session.title
        )
        self.db.commit()
        self.db.refresh(scan_session)
        return scan_session

    def close_scan_session(self, session_id: str, actor: User, now: Optional[datetime] = None) -> bool:
        """Close the open window. False when there was none."""
        now = now or datetime.utcnow()
        active = self.get_active(session_id, now)
        if not active:
            return False
        active.closed_at = now
        session = self.db.query(SessionModel).filter(SessionModel.id == session_id).first()
        AuditService(self.db).record(
            actor, AuditAction.ATTENDANCE_SCAN_CLOSED, "session", str(session_id),
            target_label=session.title if session else None,
        )
        self.db.commit()
        return True

    def to_dict(self, scan_session: AttendanceScanSession, now: Optional[datetime] = None) -> dict:
        now = now or datetime.utcnow()
        expires_at = scan_session.closed_at or scan_session.opened_at + SCAN_WINDOW
        return {
            "id": str(scan_session.id),
            "sessionId": str(scan_session.session_id),
            "code": scan_session.code,
            "scanUrl": f"{settings.FRONTEND_BASE_URL.rstrip('/')}/presence/{scan_session.code}",
            "openedAt": scan_session.opened_at.isoformat(),
            "expiresAt": expires_at.isoformat(),
            "active": self.is_active(scan_session, now),
        }

    # --- scanning ------------------------------------------------------------------------------------

    def scan(self, code: str, user: User, now: Optional[datetime] = None) -> ScanResult:
        now = now or datetime.utcnow()
        scan_session = self.db.query(AttendanceScanSession).filter(AttendanceScanSession.code == code).first()
        if not scan_session:
            raise self.ScanNotFound(code)
        if not self.is_active(scan_session, now):
            raise self.ScanClosed(code)

        session = self.db.query(SessionModel).filter(SessionModel.id == scan_session.session_id).first()
        registration = (
            self.db.query(SessionRegistration)
            .filter(SessionRegistration.session_id == session.id, SessionRegistration.user_id == user.id)
            .first()
        )
        # Guests only see the séance they were invited to: that includes scanning for it
        if user.role == "guest" and not registration:
            raise self.NotInvited(code)

        already = (
            self.db.query(Attendance)
            .filter(Attendance.session_id == session.id, Attendance.user_id == user.id)
            .first()
        )
        if already:
            return ScanResult(session.title, already_recorded=True)

        self.db.add(
            Attendance(session_id=session.id, user_id=user.id, present=True, method="qr", recorded_at=now, recorded_by=user.id)
        )
        # Keep the registration (and the existing attendance stats built on it) in line
        if registration:
            registration.attended = True
        else:
            self.db.add(SessionRegistration(session_id=session.id, user_id=user.id, attended=True))
            session.registered = (session.registered or 0) + 1

        try:
            self.db.commit()
        except IntegrityError:
            # Two scans of the same person at the same instant: the other one won
            self.db.rollback()
            return ScanResult(session.title, already_recorded=True)
        return ScanResult(session.title, already_recorded=False)
