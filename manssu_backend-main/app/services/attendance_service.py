"""Presence: QR scans, manual entry and a posteriori correction.

The Secretary or an admin opens a QR scan window for a séance; members and invited guests scan the
code, log in, and their presence is recorded. The window closes by itself one hour after it
opened: that is checked at every scan, so no scheduled job is needed.

Every way of recording a presence goes through `_write_presence`, so the dated history
(`attendances`), the registrations the rest of the app reads (`attended`) and the séance's
attendance rate always agree.
"""
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.cache import dashboard_cache, list_cache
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


@dataclass(frozen=True)
class BulkPresenceResult:
    updated: int
    skipped: List[Dict[str, str]] = field(default_factory=list)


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
        registration = self._registration(session.id, user.id)
        # Guests only see the séance they were invited to: that includes scanning for it
        if user.role == "guest" and not registration:
            raise self.NotInvited(code)

        if self._attendance(session.id, user.id):
            return ScanResult(session.title, already_recorded=True)

        self._write_presence(session, user, True, method="qr", actor_id=user.id, now=now)
        self._refresh_attendance_rate(session)
        try:
            self.db.commit()
        except IntegrityError:
            # Two scans of the same person at the same instant: the other one won
            self.db.rollback()
            return ScanResult(session.title, already_recorded=True)
        self._invalidate_cache()
        return ScanResult(session.title, already_recorded=False)

    # --- manual entry and correction -----------------------------------------------------------------

    def set_presence_bulk(
        self,
        session_id: str,
        user_ids: Iterable,
        present: bool,
        actor: User,
        now: Optional[datetime] = None,
    ) -> BulkPresenceResult:
        """Mark many people present or absent in one go (admins, Secretary). Re-running it, or
        correcting a QR presence, is allowed: only real changes are written and traced."""
        now = now or datetime.utcnow()
        session = self.db.query(SessionModel).filter(SessionModel.id == session_id).first()
        if not session:
            raise self.SessionNotFound(session_id)

        wanted = list(dict.fromkeys(str(uid) for uid in user_ids))
        users = {str(u.id): u for u in self.db.query(User).filter(User.id.in_(wanted)).all()} if wanted else {}
        audit = AuditService(self.db)

        updated = 0
        skipped: List[Dict[str, str]] = []
        for uid in wanted:
            user = users.get(uid)
            if user is None:
                skipped.append({"userId": uid, "reason": "unknown_user"})
                continue
            if user.role == "guest" and not self._registration(session.id, user.id):
                skipped.append({"userId": uid, "reason": "guest_not_invited"})
                continue

            before = self._write_presence(session, user, present, method="manual", actor_id=actor.id, now=now)
            if before.unchanged:
                continue
            updated += 1
            audit.record(
                actor,
                AuditAction.ATTENDANCE_SET,
                "user",
                str(user.id),
                target_label=user.email,
                before=None if before.previous is None else {"present": before.previous},
                after={"present": present, "sessionId": str(session.id), "sessionTitle": session.title},
            )

        self._refresh_attendance_rate(session)
        self.db.commit()
        self._invalidate_cache()
        return BulkPresenceResult(updated=updated, skipped=skipped)

    def list_records(self, session_id: str) -> List[dict]:
        if not self.db.query(SessionModel.id).filter(SessionModel.id == session_id).first():
            raise self.SessionNotFound(session_id)
        rows = (
            self.db.query(Attendance, User)
            .join(User, User.id == Attendance.user_id)
            .filter(Attendance.session_id == session_id)
            .order_by(Attendance.recorded_at)
            .all()
        )
        return [
            {
                "userId": str(user.id),
                "name": f"{user.first_name} {user.last_name}".strip(),
                "present": attendance.present,
                "method": attendance.method,
                "recordedAt": attendance.recorded_at.isoformat(),
                "recordedBy": str(attendance.recorded_by) if attendance.recorded_by else None,
            }
            for attendance, user in rows
        ]

    # --- shared write path ---------------------------------------------------------------------------

    @dataclass
    class _Previous:
        previous: Optional[bool]  # None when there was no history row yet
        present: bool
        unchanged: bool

    def _registration(self, session_id, user_id) -> Optional[SessionRegistration]:
        return (
            self.db.query(SessionRegistration)
            .filter(SessionRegistration.session_id == session_id, SessionRegistration.user_id == user_id)
            .first()
        )

    def _attendance(self, session_id, user_id) -> Optional[Attendance]:
        return (
            self.db.query(Attendance)
            .filter(Attendance.session_id == session_id, Attendance.user_id == user_id)
            .first()
        )

    def _write_presence(
        self, session: SessionModel, user: User, present: bool, method: str, actor_id, now: datetime
    ) -> "AttendanceService._Previous":
        """Record one person's presence in the history and keep their registration in line.
        Returns what was there before so callers can tell a real change from a repeat."""
        attendance = self._attendance(session.id, user.id)
        registration = self._registration(session.id, user.id)

        if registration:
            registration.attended = present
        elif present:
            self.db.add(SessionRegistration(session_id=session.id, user_id=user.id, attended=True))
            session.registered = (session.registered or 0) + 1

        if attendance is None:
            self.db.add(
                Attendance(
                    session_id=session.id, user_id=user.id, present=present,
                    method=method, recorded_at=now, recorded_by=actor_id,
                )
            )
            return self._Previous(previous=None, present=present, unchanged=False)

        previous = attendance.present
        unchanged = previous == present
        if not unchanged:
            attendance.present = present
            attendance.method = method
            attendance.recorded_at = now
            attendance.recorded_by = actor_id
        return self._Previous(previous=previous, present=present, unchanged=unchanged)

    def _refresh_attendance_rate(self, session: SessionModel) -> None:
        self.db.flush()
        registrations = self.db.query(SessionRegistration).filter(SessionRegistration.session_id == session.id)
        total = registrations.count()
        attended = registrations.filter(SessionRegistration.attended.is_(True)).count()
        session.attendance_rate = (attended / total) * 100 if total else None

    @staticmethod
    def _invalidate_cache() -> None:
        list_cache.invalidate_pattern("sessions_list")
        dashboard_cache.invalidate_pattern("member_dashboard")
        dashboard_cache.invalidate_pattern("admin_dashboard")
