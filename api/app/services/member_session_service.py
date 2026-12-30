"""Login sessions of the Espace Membre (EM-008).

- open(): one session per successful login, i.e. per device. Its id is the claim
  "sid" of the JWT; the session ends at the JWT expiry at the latest.
- check(): on every authenticated request. A session is valid while it is neither
  revoked, nor past expires_at, nor idle for SESSION_IDLE_TIMEOUT_MINUTES.
  last_seen_at is written at most once per SESSION_TOUCH_INTERVAL_MINUTES.
- revoke(): logout, only the session of the token used.
- revoke_all_for_user(): suspension, every open session of the member.
- purge_ended(): daily cron, deletes sessions ended for SESSION_RETENTION_DAYS.
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.member_session import MemberSession


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_uuid(value) -> Optional[uuid.UUID]:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


class MemberSessionService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def idle_timeout() -> timedelta:
        return timedelta(minutes=settings.SESSION_IDLE_TIMEOUT_MINUTES)

    def open(self, user_id, expires_at: Optional[datetime] = None) -> MemberSession:
        now = _now()
        session = MemberSession(
            id=uuid.uuid4(),
            user_id=_as_uuid(user_id),
            expires_at=expires_at or now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
            last_seen_at=now,
            created_at=now,
        )
        self.db.add(session)
        self.db.commit()
        return session

    def is_active(self, session: MemberSession, now: Optional[datetime] = None) -> bool:
        now = now or _now()
        return (
            session.revoked_at is None
            and now < session.expires_at
            and now < session.last_seen_at + self.idle_timeout()
        )

    def check(self, session_id, user_id) -> Optional[MemberSession]:
        """The open session `session_id` of `user_id`, or None. Touches last_seen_at."""
        sid, uid = _as_uuid(session_id), _as_uuid(user_id)
        if sid is None or uid is None:
            return None
        session = self.db.get(MemberSession, sid)
        now = _now()
        if session is None or session.user_id != uid or not self.is_active(session, now):
            return None
        if now - session.last_seen_at >= timedelta(minutes=settings.SESSION_TOUCH_INTERVAL_MINUTES):
            session.last_seen_at = now
            self.db.commit()
        return session

    def revoke(self, session: MemberSession) -> None:
        if session.revoked_at is None:
            session.revoked_at = _now()
            self.db.commit()

    def revoke_all_for_user(self, user_id, commit: bool = True) -> int:
        count = (
            self.db.query(MemberSession)
            .filter(MemberSession.user_id == _as_uuid(user_id), MemberSession.revoked_at.is_(None))
            .update({MemberSession.revoked_at: _now()}, synchronize_session=False)
        )
        if commit:
            self.db.commit()
        return count

    def purge_ended(self) -> int:
        """Deletes the sessions that ended more than SESSION_RETENTION_DAYS ago, whatever
        the cause: expiry, inactivity or revocation."""
        cutoff = _now() - timedelta(days=settings.SESSION_RETENTION_DAYS)
        count = (
            self.db.query(MemberSession)
            .filter(or_(
                MemberSession.expires_at < cutoff,
                MemberSession.last_seen_at < cutoff - self.idle_timeout(),
                MemberSession.revoked_at < cutoff,
            ))
            .delete(synchronize_session=False)
        )
        self.db.commit()
        return count
