"""Scan of the attendance QR (EM-017). The EB opens a window in public.attendance_windows
(EB-028); the QR leads to /presence?f=<window id>&c=<code>.

The code is checked here, at each scan, never on the phone (EB api/docs/SEANCES_API.md §8):
number = Unix time in seconds // rotation_seconds, code = the first 32 hex characters of
HMAC-SHA256(secret, "<window id>:<number>"); the current number and the previous one are
accepted. The secret never leaves the API.

A login takes longer than a code lives: check() gives a short token signed by the EM, so the
member who logs in after scanning does not need to scan again. The token only stands for the
code: the window must still be open when the attendance is recorded.
"""
import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.audit_context import set_audit_reason
from app.core.config import settings
from app.models.attendance import AttendanceWindow, SessionAttendance
from app.models.session import Session as SessionModel, SessionRegistration
from app.services.em_parameters import get_parameter
from app.services.session_status import CANCELLED, session_status

SCAN_TOKEN_TYPE = "qr_scan"
SCAN_TOKEN_LIFETIME = timedelta(minutes=10)
CLOSED_MESSAGE = "Ce QR code n'est plus valable. Scannez le code affiché en ce moment dans la salle."


class ScanRefused(Exception):
    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class ScanResult:
    session_id: str
    session_title: str
    already_recorded: bool


def qr_code(secret: str, window_id: str, number: int) -> str:
    digest = hmac.new(secret.encode(), f"{window_id}:{number}".encode(), hashlib.sha256).hexdigest()
    return digest[:32]


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.now(timezone.utc)


def code_is_valid(window: AttendanceWindow, code: str, now: Optional[datetime] = None) -> bool:
    """The code of the current period or of the previous one."""
    number = int(_now(now).timestamp()) // window.rotation_seconds
    code = (code or "").strip().lower()
    return any(
        hmac.compare_digest(qr_code(window.secret, str(window.id), n), code) for n in (number, number - 1)
    )


class AttendanceScanService:
    def __init__(self, db: Session):
        self.db = db

    def _open_window(self, window_id: str, now: datetime) -> tuple[AttendanceWindow, SessionModel]:
        """The window, if it is open now and its session is not cancelled (else ScanRefused 410)."""
        try:
            window_uuid = uuid.UUID(str(window_id))
        except ValueError:
            raise ScanRefused(CLOSED_MESSAGE, 410)
        window = self.db.query(AttendanceWindow).filter(AttendanceWindow.id == window_uuid).first()
        session = self.db.get(SessionModel, window.session_id) if window else None
        if (
            window is None
            or session is None
            or window.closed_at is not None
            or (window.closes_at is not None and now >= window.closes_at)
            or session_status(session) == CANCELLED
        ):
            raise ScanRefused(CLOSED_MESSAGE, 410)
        return window, session

    def check(self, window_id: str, code: str, now: Optional[datetime] = None) -> str:
        """Check a scanned code (before the login) and return a short token for that window."""
        now = _now(now)
        window, _ = self._open_window(window_id, now)
        if not code_is_valid(window, code, now):
            raise ScanRefused(CLOSED_MESSAGE, 410)
        payload = {"typ": SCAN_TOKEN_TYPE, "win": str(window.id), "exp": now + SCAN_TOKEN_LIFETIME}
        return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    @staticmethod
    def window_of_token(token: str) -> Optional[str]:
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        except JWTError:
            return None
        return payload.get("win") if payload.get("typ") == SCAN_TOKEN_TYPE else None

    def scan(
        self,
        user_id: str,
        window_id: Optional[str] = None,
        code: Optional[str] = None,
        token: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> ScanResult:
        """Record the attendance of a registered member (method qr). Refused: a closed or
        expired window, a cancelled session, a wrong code (410); not registered (403, with the
        message set in the EB). A second scan records nothing more."""
        now = _now(now)
        if token:
            window_id = self.window_of_token(token)
            if window_id is None:
                raise ScanRefused(CLOSED_MESSAGE, 410)
            window, session = self._open_window(window_id, now)
        else:
            window, session = self._open_window(window_id, now)
            if not code_is_valid(window, code, now):
                raise ScanRefused(CLOSED_MESSAGE, 410)

        result = ScanResult(str(session.id), session.title, already_recorded=True)
        recorded = self.db.query(SessionAttendance.id).filter(
            SessionAttendance.session_id == session.id, SessionAttendance.user_id == user_id
        ).first()
        if recorded:
            return result

        registered = self.db.query(SessionRegistration.id).filter(
            SessionRegistration.session_id == session.id, SessionRegistration.user_id == user_id
        ).first()
        if not registered:
            raise ScanRefused(get_parameter(self.db, "seances", "message_scan_non_inscrit"), 403)

        set_audit_reason(self.db, "Présence par QR")
        inserted = self.db.execute(
            insert(SessionAttendance)
            .values(session_id=session.id, user_id=user_id, method="qr", window_id=window.id)
            .on_conflict_do_nothing(constraint="uq_session_attendances_session_user")
        )
        self.db.commit()
        result.already_recorded = inserted.rowcount == 0
        return result
