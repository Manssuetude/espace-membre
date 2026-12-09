"""Alert after several consecutive absences.

A séance counts only if presence was actually taken for it (some attendance row exists):
otherwise every member would look absent from séances nobody tracked. A member is only held
to the séances held since they joined, and cancelled or future séances never count.
"""
from datetime import datetime, time
from typing import Dict, List, Optional, Tuple

from sqlalchemy import exists
from sqlalchemy.orm import Session

from app.models.absence_alert import AbsenceAlert
from app.models.attendance import Attendance
from app.models.session import Session as SessionModel
from app.models.user import User
from app.services.audit_service import AuditAction, AuditService

ABSENCE_STREAK = 3
NEVER_ATTENDED = "never"


class AbsenceAlertService:
    def __init__(self, db: Session):
        self.db = db

    # --- the check (scheduled job) -----------------------------------------------------------------

    def run(self, now: Optional[datetime] = None) -> dict:
        """Raise an alert for every member currently on a streak of ABSENCE_STREAK absences or more.
        Idempotent: an existing alert for the same streak is only updated when it grew."""
        today = (now or datetime.utcnow()).date()

        sessions = self._tracked_sessions(today)
        if not sessions:
            return {"created": 0, "updated": 0}
        present = {
            (session_id, user_id)
            for session_id, user_id in self.db.query(Attendance.session_id, Attendance.user_id).filter(
                Attendance.present.is_(True), Attendance.session_id.in_([s.id for s in sessions])
            )
        }
        existing: Dict[Tuple, AbsenceAlert] = {(a.user_id, a.streak_key): a for a in self.db.query(AbsenceAlert).all()}

        created = updated = 0
        newest_first = list(reversed(sessions))
        for member in self.db.query(User).filter(User.status == "active", User.role != "guest"):
            since = member.member_since.date() if member.member_since else None
            relevant = [s for s in newest_first if since is None or s.date >= since]

            streak = 0
            last_present_id = None
            for session in relevant:
                if (session.id, member.id) in present:
                    last_present_id = session.id
                    break
                streak += 1
            if streak < ABSENCE_STREAK:
                continue

            key = str(last_present_id) if last_present_id else NEVER_ATTENDED
            latest = relevant[0]
            alert = existing.get((member.id, key))
            if alert is None:
                self.db.add(
                    AbsenceAlert(
                        user_id=member.id, streak_key=key, consecutive_absences=streak, last_session_id=latest.id
                    )
                )
                created += 1
            elif alert.consecutive_absences != streak:
                alert.consecutive_absences = streak
                alert.last_session_id = latest.id
                updated += 1

        self.db.commit()
        return {"created": created, "updated": updated}

    def _tracked_sessions(self, today) -> List[SessionModel]:
        """Held séances where presence was taken, oldest first."""
        rows = (
            self.db.query(SessionModel)
            .filter(
                SessionModel.date.isnot(None),
                SessionModel.date <= today,
                SessionModel.status != "cancelled",
                exists().where(Attendance.session_id == SessionModel.id),
            )
            .all()
        )
        return sorted(rows, key=lambda s: (s.date, s.start_time or time.min))

    # --- reading and following up -----------------------------------------------------------------

    def list_alerts(self, include_followed_up: bool = False) -> List[dict]:
        query = (
            self.db.query(AbsenceAlert, User, SessionModel)
            .join(User, User.id == AbsenceAlert.user_id)
            .outerjoin(SessionModel, SessionModel.id == AbsenceAlert.last_session_id)
        )
        if not include_followed_up:
            query = query.filter(AbsenceAlert.followed_up.is_(False))
        rows = query.order_by(AbsenceAlert.consecutive_absences.desc(), AbsenceAlert.created_at.desc()).all()

        follower_ids = {alert.followed_up_by for alert, _, _ in rows if alert.followed_up_by}
        followers = (
            {u.id: u.email for u in self.db.query(User).filter(User.id.in_(follower_ids))} if follower_ids else {}
        )
        return [self._to_dict(alert, user, session, followers.get(alert.followed_up_by)) for alert, user, session in rows]

    def follow_up(self, alert_id: str, followed_up: bool, note: Optional[str], actor: User) -> Optional[dict]:
        """Say whether an admin got back in touch with the person (and undo it). None when unknown."""
        alert = self.db.query(AbsenceAlert).filter(AbsenceAlert.id == alert_id).first()
        if alert is None:
            return None
        user = self.db.query(User).filter(User.id == alert.user_id).first()

        was = alert.followed_up
        alert.followed_up = followed_up
        alert.followed_up_at = datetime.utcnow() if followed_up else None
        alert.followed_up_by = actor.id if followed_up else None
        alert.follow_up_note = (note or None) if followed_up else None

        if was != followed_up:
            AuditService(self.db).record(
                actor,
                AuditAction.ATTENDANCE_ALERT_FOLLOWED_UP,
                "user",
                str(alert.user_id),
                target_label=user.email if user else None,
                before={"followedUp": was},
                after={"followedUp": followed_up, "consecutiveAbsences": alert.consecutive_absences},
            )
        self.db.commit()

        session = (
            self.db.query(SessionModel).filter(SessionModel.id == alert.last_session_id).first()
            if alert.last_session_id
            else None
        )
        return self._to_dict(alert, user, session, actor.email if followed_up else None)

    @staticmethod
    def _to_dict(alert: AbsenceAlert, user: User, session: Optional[SessionModel], follower_email: Optional[str]) -> dict:
        return {
            "id": str(alert.id),
            "userId": str(user.id),
            "name": f"{user.first_name} {user.last_name}".strip(),
            "email": user.email,
            "consecutiveAbsences": alert.consecutive_absences,
            "lastSessionTitle": session.title if session else None,
            "lastSessionDate": session.date.isoformat() if session and session.date else None,
            "createdAt": alert.created_at.isoformat(),
            "followedUp": alert.followed_up,
            "followedUpAt": alert.followed_up_at.isoformat() if alert.followed_up_at else None,
            "followedUpBy": follower_email,
            "followUpNote": alert.follow_up_note,
        }
