"""Data for the "health of the association" dashboard, in two levels.

Level 1 (association): the whole life of the association. Level 2 (Secretariat and members): what the
Secretariat acts on. Every figure is a metric `{value, drilldown, alert}`: `drilldown` is the API list
that shows exactly what the number counts, so a figure can always be traced to its source, and an alert
figure opens the filtered list.

The indicators below are a first proposal: which ones matter is still to be defined with the commissions
(open point EM-131), so they live in one place and are easy to change."""
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.profile import missing_required_fields
from app.models.absence_alert import AbsenceAlert
from app.models.attendance import Attendance
from app.models.audit_log import AuditLog
from app.models.commission import Commission
from app.models.guest_decision import GuestDecision
from app.models.poll import Poll
from app.models.resource import Resource
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.theme import Theme
from app.models.user import User
from app.services.audit_service import AuditAction
from app.services.integration_service import GUEST_SESSION_LIMIT, IntegrationService
from app.services.member_counts import MemberCounts

TREND_SESSIONS = 12


def metric(value, drilldown: Optional[str] = None, alert: bool = False) -> Dict:
    return {"value": value, "drilldown": drilldown, "alert": alert and bool(value)}


class PilotageService:
    def __init__(self, db: Session):
        self.db = db

    # --- level 1: the association --------------------------------------------------------------------------

    def association(self, now: Optional[datetime] = None) -> dict:
        now = now or datetime.utcnow()
        today, year_ago = now.date(), now.date() - timedelta(days=365)
        counts = MemberCounts(self.db)

        held = self.db.query(SessionModel).filter(
            SessionModel.status == "completed", SessionModel.date >= year_ago, SessionModel.date <= today
        )
        average_rate = held.filter(SessionModel.attendance_rate.isnot(None)).with_entities(func.avg(SessionModel.attendance_rate)).scalar()
        average_grade = held.filter(SessionModel.average_grade.isnot(None)).with_entities(func.avg(SessionModel.average_grade)).scalar()
        commissions = self.db.query(Commission).filter(Commission.status == "active")

        return {
            "generatedAt": now.isoformat(),
            "members": {
                "active": metric(counts.active(), "/api/v1/members?status=active"),
                "suspended": metric(counts.suspended(), "/api/v1/members?status=suspended", alert=True),
                "left": metric(counts.left(), "/api/v1/members?status=left"),
                "guests": metric(counts.guests(), "/api/v1/integration/guests"),
            },
            "sessions": {
                "heldLast12Months": metric(held.count(), "/api/v1/sessions?status=completed"),
                "upcoming": metric(
                    self.db.query(SessionModel).filter(SessionModel.date >= today, SessionModel.status != "cancelled").count(),
                    "/api/v1/sessions?status=upcoming",
                ),
                "averageAttendanceRate": metric(round(float(average_rate), 1) if average_rate is not None else None),
                "averageGrade": metric(round(float(average_grade), 2) if average_grade is not None else None),
            },
            "participation": {
                "openPolls": metric(self.db.query(Poll).filter(Poll.status == "active").count(), "/api/v1/polls?status=active"),
            },
            "content": {
                "approvedResources": metric(self.db.query(Resource).filter(Resource.status == "approved").count(), "/api/v1/resources"),
                "resourcesToReview": metric(
                    self.db.query(Resource).filter(Resource.status == "pending").count(), "/api/v1/resources/pending", alert=True
                ),
                "themesToReview": metric(
                    self.db.query(Theme).filter(Theme.status == "pending").count(), "/api/v1/themes?status=pending", alert=True
                ),
            },
            "commissions": {
                "active": metric(commissions.count(), "/api/v1/commissions"),
                "withoutLeader": metric(commissions.filter(Commission.leader_id.is_(None)).count(), "/api/v1/commissions", alert=True),
            },
        }

    # --- level 2: Secretariat and members -----------------------------------------------------------------------

    def secretariat(self, now: Optional[datetime] = None) -> dict:
        now = now or datetime.utcnow()
        guests = IntegrationService(self.db).list_guests(decision="pending")
        at_limit = [g for g in guests if g["sessionsConsumed"] >= GUEST_SESSION_LIMIT]
        since = now - timedelta(days=30)

        return {
            "generatedAt": now.isoformat(),
            "absences": {
                "openAlerts": metric(
                    self.db.query(AbsenceAlert).filter(AbsenceAlert.followed_up.is_(False)).count(),
                    "/api/v1/attendance/absence-alerts", alert=True,
                ),
                "followedUpAlerts": metric(
                    self.db.query(AbsenceAlert).filter(AbsenceAlert.followed_up.is_(True)).count(),
                    "/api/v1/attendance/absence-alerts?includeFollowedUp=true",
                ),
            },
            "guests": {
                "awaitingDecision": metric(len(guests), "/api/v1/integration/guests?decision=pending", alert=True),
                "atSessionLimit": metric(len(at_limit), "/api/v1/integration/guests?decision=pending", alert=True),
            },
            "members": {
                "toConfirm": metric(self._members_to_confirm()),
                "incompleteProfile": metric(self._incomplete_profiles(), alert=True),
                "refusingPhoto": metric(self._count_members(User.photo_refused.is_(True))),
                "refusingVideo": metric(self._count_members(User.video_refused.is_(True))),
            },
            "activity": {
                "suspensionsLast30Days": metric(
                    self._audit_count(AuditAction.USER_SUSPENDED, since),
                    f"/api/v1/audit-log?action={AuditAction.USER_SUSPENDED}",
                ),
                "removalsLast30Days": metric(
                    self._audit_count(AuditAction.USER_REMOVED, since),
                    f"/api/v1/audit-log?action={AuditAction.USER_REMOVED}",
                ),
            },
            "attendanceTrend": self._attendance_trend(),
        }

    def _count_members(self, *conditions) -> int:
        return self.db.query(User).filter(User.status == "active", User.role != "guest", *conditions).count()

    def _members_to_confirm(self) -> int:
        """Members validated from the guest stage whose membership is not confirmed yet."""
        validated = self.db.query(GuestDecision.user_id).filter(GuestDecision.decision == "validated")
        return (
            self.db.query(User)
            .filter(User.status == "active", User.role == "member", User.welcome_confirmed_at.is_(None), User.id.in_(validated))
            .count()
        )

    def _incomplete_profiles(self) -> int:
        members = self.db.query(User).filter(User.status == "active", User.role != "guest").all()
        return sum(1 for member in members if missing_required_fields(member))

    def _audit_count(self, action: str, since: datetime) -> int:
        return self.db.query(AuditLog).filter(AuditLog.action == action, AuditLog.created_at >= since).count()

    def _attendance_trend(self) -> List[dict]:
        """Presence at the last séances where it was taken, oldest first."""
        tracked = (
            self.db.query(SessionModel)
            .filter(SessionModel.id.in_(self.db.query(Attendance.session_id)))
            .order_by(SessionModel.date.desc(), SessionModel.start_time.desc())
            .limit(TREND_SESSIONS)
            .all()
        )
        trend = []
        for session in reversed(tracked):
            present = self.db.query(Attendance).filter(Attendance.session_id == session.id, Attendance.present.is_(True)).count()
            registered = self.db.query(SessionRegistration).filter(SessionRegistration.session_id == session.id).count()
            trend.append(
                {
                    "sessionId": str(session.id),
                    "title": session.title,
                    "date": session.date.isoformat() if session.date else None,
                    "present": present,
                    "registered": registered,
                    "rate": round(100 * present / registered, 1) if registered else None,
                    "drilldown": f"/api/v1/attendance/sessions/{session.id}/records",
                }
            )
        return trend
