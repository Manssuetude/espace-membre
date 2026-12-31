from sqlalchemy.orm import Session
from sqlalchemy import or_, text
from typing import Optional, List
from datetime import datetime, date, time, timezone, timedelta

from app.models.session import Session, SessionRegistration
from app.models.work_group import WorkGroup
from app.models.user import User
from app.schemas.session import SessionResponse, WorkGroupResponse
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache, dashboard_cache
from app.services.em_parameters import get_parameter
from app.services.presence import is_present, registration_is_present
from app.services.session_responses import (
    group_member_out,
    registration_count,
    session_detail_response,
    session_out,
)
from app.core.audit_context import set_audit_reason
from app.services.session_status import (
    CANCELLED,
    COMPLETED,
    ONGOING,
    SESSION_TIMEZONE,
    STATUSES,
    UPCOMING,
    session_status,
    status_is,
)


REGISTRATION_CLOSED_MESSAGE = "Les inscriptions sont fermées : la séance a commencé."


class RegistrationRefused(Exception):
    """A member's registration or unregistration is refused (EM-016), with the message shown."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def session_starts_at(session) -> Optional[datetime]:
    """Start of a session in Paris time; without a start time, the start of its day."""
    if session.date is None:
        return None
    return datetime.combine(session.date, session.start_time or time(0, 0), tzinfo=SESSION_TIMEZONE)


def registration_is_open(session, now: Optional[datetime] = None) -> bool:
    """Registrations close when the session starts (EM-016), and for a cancelled or ended one."""
    if session_status(session, now) in (CANCELLED, COMPLETED):
        return False
    starts_at = session_starts_at(session)
    if starts_at is None:
        return True  # not scheduled yet
    return (now or datetime.now(SESSION_TIMEZONE)) < starts_at


# A member has one week after the end of a session to give their opinion (EM-020).
RATING_WINDOW = timedelta(days=7)


def session_ends_at(session) -> Optional[datetime]:
    """End of a session in Paris time; without an end time, the end of its day."""
    if session.date is None:
        return None
    return datetime.combine(session.date, session.end_time or time(23, 59), tzinfo=SESSION_TIMEZONE)


def rating_deadline(session) -> Optional[datetime]:
    ends_at = session_ends_at(session)
    return ends_at + RATING_WINDOW if ends_at else None


def rating_is_open(session, now: Optional[datetime] = None) -> bool:
    """An opinion can be given once the session is over (completed or past its end),
    for one week after its end. Never for a cancelled session."""
    if session.status == "cancelled":
        return False
    now = now or datetime.now(SESSION_TIMEZONE)
    ends_at = session_ends_at(session)
    if ends_at is None:
        return False
    over = session_status(session, now) == COMPLETED or now >= ends_at
    return over and now <= ends_at + RATING_WINDOW
# EM-023: a guest reaches only the sessions they are invited to while these are upcoming
# or ongoing (status computed in Paris time). Access closes at the end of the session and
# opens again with a new invitation (a new registration).
GUEST_OPEN_STATUSES = (UPCOMING, ONGOING)
GUEST_ACCESS_ENDED_MESSAGE = (
    "Votre accès invité a pris fin après votre dernière séance. "
    "Contactez l'association pour être invité à une nouvelle séance."
)


class SessionService:
    def __init__(self, db: Session):
        self.db = db
    
    def _invalidate_cache(self):
        """Invalidate all session-related caches"""
        list_cache.invalidate_pattern("sessions_list")
        dashboard_cache.invalidate_pattern("member_dashboard")
        dashboard_cache.invalidate_pattern("admin_dashboard")
    
    def _guest_open_sessions(self, user_id: str):
        """Sessions a guest is registered to (invited) that are upcoming or ongoing now."""
        return self.db.query(Session.id).join(
            SessionRegistration, SessionRegistration.session_id == Session.id
        ).filter(
            SessionRegistration.user_id == user_id,
            or_(*(status_is(status) for status in GUEST_OPEN_STATUSES)),
        )

    def guest_open_session_ids(self, user_id: str) -> list:
        """Ids of the sessions a guest may open now (EM-023)."""
        return [row.id for row in self._guest_open_sessions(user_id).all()]

    def guest_has_access(self, user_id: str) -> bool:
        """
        A guest keeps access while one of their sessions is upcoming or ongoing (EM-023).
        Derived from registrations, so a new invitation opens it again.
        """
        return self._guest_open_sessions(user_id).first() is not None

    def guest_rating_sessions(self, user_id: str, now: Optional[datetime] = None) -> list:
        """Sessions a guest may still give their opinion on (EM-023, decision of 31/12):
        registered, marked present (same rule as a member, see rate_session), no opinion
        yet, and within the week after the end of the session. Most recent end first."""
        rows = self.db.query(Session).join(
            SessionRegistration, SessionRegistration.session_id == Session.id
        ).filter(
            SessionRegistration.user_id == user_id,
            registration_is_present(),
            SessionRegistration.rating.is_(None),
        ).all()
        open_ = [session for session in rows if rating_is_open(session, now)]
        return sorted(open_, key=session_ends_at, reverse=True)

    def guest_can_rate(self, user_id: str) -> bool:
        """True while a guest has an opinion to give: opens the login and the one
        rating route, never the rest of the EM (EM-023)."""
        return bool(self.guest_rating_sessions(user_id))

    @staticmethod
    def _filtered(query, status, theme, search, date_from, date_to):
        """Filters of the list: computed status (Paris time), never the stored column (EM-016)."""
        if status and status != "all":
            query = query.filter(status_is(status)) if status in STATUSES else query.filter(False)
        if theme:
            query = query.filter(Session.theme == theme)
        if search:
            search_term = f"%{search.lower()}%"
            query = query.filter(or_(Session.title.ilike(search_term), Session.theme.ilike(search_term)))
        if date_from:
            query = query.filter(Session.date >= date_from)
        if date_to:
            query = query.filter(Session.date <= date_to)
        return query

    def get_sessions(
        self,
        status: Optional[str] = None,
        theme: Optional[str] = None,
        search: Optional[str] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        page: int = 1,
        limit: int = 10,
        user_id: Optional[str] = None
    ) -> PaginatedResponse[SessionResponse]:
        """Get all sessions with filtering and pagination"""
        # Check if user is a guest
        from app.models.user import User
        is_guest = False
        if user_id:
            user = self.db.query(User).filter(User.id == user_id).first()
            if user and user.role == "guest":
                is_guest = True
        
        # No cache (EM-016): the status is computed at read time, and a session created or
        # cancelled in the Espace Bureau must show at the next read.
        query = self.db.query(Session)
        
        # Guests only see the sessions they are invited to, while open (EM-023)
        if is_guest and user_id:
            query = query.filter(Session.id.in_(self._guest_open_sessions(user_id).subquery().select()))
        
        query = self._filtered(query, status, theme, search, date_from, date_to)
        total = query.count()
        offset = (page - 1) * limit
        sessions = query.order_by(Session.date.desc(), Session.created_at.desc()).offset(offset).limit(limit).all()
        
        result = PaginatedResponse(
            data=[session_out(self.db, s, user_id=user_id) for s in sessions],
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit
        )
        return result
    
    def get_session_by_id(self, session_id: str, include_details: bool = False, user_id: Optional[str] = None, include_ratings: bool = False) -> Optional[SessionResponse]:
        """Get session by ID"""
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            return None
        
        # Guests only reach the session they are invited to, while open (EM-023)
        is_guest = False
        if user_id:
            user = self.db.query(User).filter(User.id == user_id).first()
            is_guest = bool(user and user.role == "guest")
            if is_guest and session.id not in self.guest_open_session_ids(user_id):
                return None
        
        if include_details:
            result = session_detail_response(self.db, session, user_id=user_id, include_ratings=include_ratings)
            if is_guest:
                # The session and its resources only: no work groups, polls nor attendants.
                result.workGroups, result.polls, result.attendants = [], [], []
            return result
        return session_out(self.db, session, user_id=user_id)
    
    def _lock_registrations(self, session_id) -> None:
        """Serializes the registrations of one session until the end of the transaction,
        without a right on public.sessions (SELECT FOR UPDATE would need UPDATE)."""
        self.db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:sid, 0))"), {"sid": str(session_id)})

    def register_for_session(self, session_id: str, user_id: str) -> None:
        """A member registers in one click (EM-016).

        Refused (RegistrationRefused) when the session does not exist, has started, is full
        (message set in the EB, seances.message_seance_complete) or the member is already
        registered. No waiting list. The registrations of the session are locked so that two
        last-minute registrations cannot both take the last seat.
        """
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            raise RegistrationRefused("Séance introuvable", 404)
        if not registration_is_open(session):
            raise RegistrationRefused(REGISTRATION_CLOSED_MESSAGE)

        self._lock_registrations(session.id)
        existing = self.db.query(SessionRegistration).filter(
            SessionRegistration.session_id == session.id,
            SessionRegistration.user_id == user_id,
        ).first()
        if existing:
            raise RegistrationRefused("Vous êtes déjà inscrit à cette séance")

        count = registration_count(self.db, session.id)
        if count >= session.max_participants:
            raise RegistrationRefused(get_parameter(self.db, "seances", "message_seance_complete"), 409)

        self.db.add(SessionRegistration(session_id=session.id, user_id=user_id, source="app"))
        self.db.commit()
        self._invalidate_cache()

    def unregister_from_session(self, session_id: str, user_id: str) -> None:
        """A member unregisters in one click, until the session starts (EM-016)."""
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            raise RegistrationRefused("Séance introuvable", 404)
        registration = self.db.query(SessionRegistration).filter(
            SessionRegistration.session_id == session.id,
            SessionRegistration.user_id == user_id,
        ).first()
        if not registration:
            raise RegistrationRefused("Vous n'êtes pas inscrit à cette séance")
        if not registration_is_open(session):
            raise RegistrationRefused("La séance a commencé : la désinscription n'est plus possible.")

        self.db.delete(registration)
        self.db.commit()
        self._invalidate_cache()

    def rate_session(self, session_id: str, user_id: str, rating: int, comment: Optional[str] = None) -> None:
        """Give one's opinion on a session (EM-020): optional, anonymous, once.

        Refused (RegistrationRefused) unless the member attended the session, the session
        is over and its end was less than a week ago, and the member has not given an
        opinion yet. Only the member's registration row is written; public.sessions (EB)
        is not (the average is computed when read). The author is never returned.
        """
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            raise RegistrationRefused("Séance introuvable", 404)
        registration = self.db.query(SessionRegistration).filter(
            SessionRegistration.session_id == session.id,
            SessionRegistration.user_id == user_id,
        ).first()
        if not registration or not is_present(self.db, session.id, user_id):
            raise RegistrationRefused("Seuls les participants présents peuvent donner leur avis sur la séance.", 403)
        if not rating_is_open(session):
            raise RegistrationRefused("Le délai pour donner votre avis sur cette séance est passé.")
        if registration.rating is not None:
            raise RegistrationRefused("Vous avez déjà donné votre avis sur cette séance.", 409)

        set_audit_reason(self.db, "Avis sur une séance")
        registration.rating = rating
        registration.comment = (comment or "").strip() or None
        registration.rated_at = datetime.now(timezone.utc)
        self.db.commit()
        self._invalidate_cache()

    def get_session_groups(self, session_id: str) -> List[WorkGroupResponse]:
        """Get work groups for a session"""
        groups = self.db.query(WorkGroup).filter(
            WorkGroup.session_id == session_id
        ).all()
        
        result = []
        for group in groups:
            members = []
            for member in group.members:
                user = self.db.query(User).filter(User.id == member.user_id).first()
                if user:
                    members.append(group_member_out(user, member.is_leader))
            result.append(WorkGroupResponse(
                id=str(group.id), name=group.name, letter=group.letter, color=group.color, members=members
            ))
        return result
