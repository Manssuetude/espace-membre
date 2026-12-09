"""The Integration commission's view of guests: who they are, how many of their invited séances
they used, and the decision to validate or refuse them.

Becoming a member (validation) goes through UserService.upgrade_guest_to_member, the single
place where a guest is promoted, so the decision is recorded whoever triggers it."""
from typing import Dict, List, Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.guest_decision import GuestDecision
from app.models.invitation_request import InvitationRequest
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.user import User
from app.services.audit_service import AuditAction, AuditService
from app.services.user_service import UserService

# Oral rule of the association: a guest may attend three séances before joining or leaving
GUEST_SESSION_LIMIT = 3


class IntegrationService:
    class NotAGuest(Exception):
        """The person is not a guest (any more): nothing to decide."""

    def __init__(self, db: Session):
        self.db = db

    # --- reading ---------------------------------------------------------------------------------------

    def list_guests(self, session_id: Optional[str] = None, decision: Optional[str] = None) -> List[dict]:
        query = self.db.query(User).filter(User.role == "guest", User.status == "active")
        if session_id:
            query = query.filter(
                User.id.in_(
                    self.db.query(SessionRegistration.user_id).filter(SessionRegistration.session_id == session_id)
                )
            )
        guests = query.order_by(func.lower(User.last_name), func.lower(User.first_name), User.id).all()
        if not guests:
            return []

        ids = [g.id for g in guests]
        sessions = self._sessions_by_guest(ids)
        decisions = self._latest_decisions(ids)
        profiles = self._mini_profiles([g.email for g in guests])

        result = []
        for guest in guests:
            latest = decisions.get(guest.id)
            if decision == "pending" and latest is not None:
                continue
            if decision in ("validated", "refused") and (latest is None or latest["decision"] != decision):
                continue
            guest_sessions = sessions.get(guest.id, [])
            consumed = sum(1 for s in guest_sessions if s["attended"])
            result.append(
                {
                    "id": str(guest.id),
                    "firstName": guest.first_name,
                    "lastName": guest.last_name,
                    "name": f"{guest.first_name} {guest.last_name}".strip(),
                    "email": guest.email,
                    "avatar": guest.avatar_url,
                    "sessions": guest_sessions,
                    "sessionsConsumed": consumed,
                    "sessionLimit": GUEST_SESSION_LIMIT,
                    "sessionsRemaining": max(GUEST_SESSION_LIMIT - consumed, 0),
                    "atLimit": consumed >= GUEST_SESSION_LIMIT,
                    "decision": latest,
                    "miniProfile": profiles.get(guest.email.lower()),
                }
            )
        return result

    def _sessions_by_guest(self, guest_ids: List) -> Dict:
        rows = (
            self.db.query(SessionRegistration.user_id, SessionRegistration.attended, SessionModel)
            .join(SessionModel, SessionModel.id == SessionRegistration.session_id)
            .filter(SessionRegistration.user_id.in_(guest_ids), SessionModel.status != "cancelled")
            .order_by(SessionModel.date)
            .all()
        )
        by_guest: Dict = {}
        for user_id, attended, session in rows:
            by_guest.setdefault(user_id, []).append(
                {
                    "id": str(session.id),
                    "title": session.title,
                    "date": session.date.isoformat() if session.date else None,
                    "attended": bool(attended),
                }
            )
        return by_guest

    def _latest_decisions(self, guest_ids: List) -> Dict:
        rows = (
            self.db.query(GuestDecision, User)
            .outerjoin(User, User.id == GuestDecision.decided_by)
            .filter(GuestDecision.user_id.in_(guest_ids))
            .order_by(GuestDecision.decided_at)
            .all()
        )
        latest: Dict = {}
        for decision, decider in rows:  # oldest first, so the last one written wins
            latest[decision.user_id] = {
                "decision": decision.decision,
                "decidedAt": decision.decided_at.isoformat(),
                "decidedBy": f"{decider.first_name} {decider.last_name}".strip() if decider else None,
                "reason": decision.reason,
            }
        return latest

    def _mini_profiles(self, emails: List[str]) -> Dict[str, dict]:
        """What the sponsoring member wrote when asking for the invitation."""
        rows = (
            self.db.query(InvitationRequest, User)
            .outerjoin(User, User.id == InvitationRequest.requested_by)
            .filter(func.lower(InvitationRequest.email).in_([e.lower() for e in emails]), InvitationRequest.status == "approved")
            .order_by(InvitationRequest.created_at)
            .all()
        )
        profiles: Dict[str, dict] = {}
        for request, sponsor in rows:
            profiles[request.email.lower()] = {
                "reason": request.reason,
                "requestedBy": f"{sponsor.first_name} {sponsor.last_name}".strip() if sponsor else None,
            }
        return profiles

    # --- deciding ------------------------------------------------------------------------------------------

    def validate(self, guest_id: str, actor: User) -> Optional[dict]:
        """Make the guest a member. None when the person does not exist, NotAGuest when they are not a guest."""
        try:
            promoted = UserService(self.db).upgrade_guest_to_member(guest_id, actor=actor)
        except ValueError as exc:
            raise self.NotAGuest(str(exc)) from exc
        if promoted is None:
            return None
        decision = self._latest_decisions([UUID(promoted.id)]).get(UUID(promoted.id))
        return {"userId": promoted.id, "role": promoted.role, "decision": decision}

    def refuse(self, guest_id: str, reason: Optional[str], actor: User) -> Optional[dict]:
        guest = self.db.query(User).filter(User.id == guest_id).first()
        if guest is None:
            return None
        if guest.role != "guest":
            raise self.NotAGuest("Seuls les invités peuvent être refusés")

        self.db.add(GuestDecision(user_id=guest.id, decision="refused", decided_by=actor.id, reason=reason or None))
        AuditService(self.db).record(
            actor,
            AuditAction.GUEST_REFUSED,
            "user",
            str(guest.id),
            target_label=guest.email,
            after={"reason": reason} if reason else None,
        )
        self.db.commit()
        return {"userId": str(guest.id), "role": guest.role, "decision": self._latest_decisions([guest.id]).get(guest.id)}
