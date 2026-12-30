from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func, text
from typing import Optional, List, Dict
from datetime import datetime, date, time, timezone, timedelta
from zoneinfo import ZoneInfo
import random
import string

from app.models.session import Session, SessionObjective, SessionRegistration
from app.models.work_group import WorkGroup, WorkGroupMember
from app.models.user import User
from app.schemas.session import (
    CreateSessionRequest,
    UpdateSessionRequest,
    SessionResponse,
    SessionDetailResponse,
    WorkGroupCreateRequest,
    WorkGroupResponse
)
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache, dashboard_cache
from app.services.em_parameters import get_parameter
from app.core.audit_context import set_audit_reason
from app.services.bulk_email_service import BulkEmailService


# Guests keep access until shortly after the end of their last session.
SESSION_TIMEZONE = ZoneInfo("Europe/Paris")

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
    if session.status in ("cancelled", "completed"):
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
    over = session.status == "completed" or now >= ends_at
    return over and now <= ends_at + RATING_WINDOW
GUEST_ACCESS_GRACE = timedelta(hours=2)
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
    
    def _calculate_session_status(self, session: Session) -> str:
        """
        Calculate the appropriate session status based on date and time.
        
        Logic:
        - If date is in the past → "completed" (unless cancelled)
        - If date is today and endTime has passed → "completed" (unless cancelled)
        - If date is today and session is currently happening → "ongoing"
        - If date is in the future → "upcoming" (unless cancelled)
        - If status is "cancelled", keep it as "cancelled"
        """
        # If already cancelled, keep it cancelled
        if session.status == "cancelled":
            return "cancelled"
        
        now = datetime.now(timezone.utc)
        today = now.date()
        current_time = now.time()
        
        # If no date is set, keep current status
        if not session.date:
            return session.status
        
        # If date is in the past
        if session.date < today:
            return "completed"
        
        # If date is in the future
        if session.date > today:
            return "upcoming"
        
        # If date is today, check times
        if session.date == today:
            # If we have both start and end times
            if session.start_time and session.end_time:
                # Session hasn't started yet
                if current_time < session.start_time:
                    return "upcoming"
                # Session is currently happening
                elif session.start_time <= current_time <= session.end_time:
                    return "ongoing"
                # Session has ended
                else:
                    return "completed"
            # If we only have end time
            elif session.end_time:
                if current_time <= session.end_time:
                    return "ongoing"
                else:
                    return "completed"
            # If we only have start time
            elif session.start_time:
                if current_time < session.start_time:
                    return "upcoming"
                else:
                    return "ongoing"
            # If no times, consider it as upcoming for today
            else:
                return "upcoming"
        
        # Default: keep current status
        return session.status

    def guest_has_access(self, user_id: str) -> bool:
        """
        A guest keeps access while at least one of their sessions is upcoming,
        ongoing, or ended less than GUEST_ACCESS_GRACE ago. Access is derived
        from registrations, so a new invite (or an admin adding a session)
        restores it automatically.
        """
        now = datetime.now(SESSION_TIMEZONE)
        sessions = self.db.query(Session).join(
            SessionRegistration, SessionRegistration.session_id == Session.id
        ).filter(
            SessionRegistration.user_id == user_id,
            Session.status != "cancelled",
            or_(Session.date.is_(None), Session.date >= (now - GUEST_ACCESS_GRACE).date())
        ).all()

        for session in sessions:
            if session.date is None:
                return True  # Not scheduled yet: still upcoming
            # Without an end time, the session is considered to last the whole day
            end_time = session.end_time or time(23, 59)
            end = datetime.combine(session.date, end_time, tzinfo=SESSION_TIMEZONE)
            if now <= end + GUEST_ACCESS_GRACE:
                return True
        return False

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
        
        # Check cache
        cache_key = f"sessions_list_status:{status or 'all'}_theme:{theme or ''}_search:{search or ''}_dateFrom:{date_from or ''}_dateTo:{date_to or ''}_page:{page}_limit:{limit}_user:{user_id or ''}_guest:{is_guest}"
        cached_data = list_cache.get(cache_key)
        if cached_data is not None:
            return cached_data
        
        query = self.db.query(Session)
        
        # Guests only see the sessions they were invited to (registered for)
        if is_guest and user_id:
            query = query.join(
                SessionRegistration,
                and_(
                    Session.id == SessionRegistration.session_id,
                    SessionRegistration.user_id == user_id
                )
            )
        
        if status and status != "all":
            query = query.filter(Session.status == status)
        
        if theme:
            query = query.filter(Session.theme == theme)
        
        if search:
            search_term = f"%{search.lower()}%"
            query = query.filter(
                or_(
                    Session.title.ilike(search_term),
                    Session.theme.ilike(search_term)
                )
            )
        
        # Date range filtering
        if date_from:
            query = query.filter(Session.date >= date_from)
        
        if date_to:
            query = query.filter(Session.date <= date_to)
        
        total = query.count()
        offset = (page - 1) * limit
        sessions = query.order_by(Session.date.desc(), Session.created_at.desc()).offset(offset).limit(limit).all()
        
        # Update status for sessions based on date/time (if needed)
        updated_sessions = []
        for session in sessions:
            calculated_status = self._calculate_session_status(session)
            if session.status != calculated_status:
                session.status = calculated_status
                session.updated_at = datetime.now(timezone.utc)
                updated_sessions.append(session)
        
        # Commit status updates if any
        if updated_sessions:
            self.db.commit()
            for session in updated_sessions:
                self.db.refresh(session)
        
        result = PaginatedResponse(
            data=[self._session_to_dict(s, user_id=user_id) for s in sessions],
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit
        )
        
        # Cache the result
        list_cache.set(cache_key, result)
        return result
    
    def get_session_by_id(self, session_id: str, include_details: bool = False, user_id: Optional[str] = None, include_ratings: bool = False) -> Optional[SessionResponse]:
        """Get session by ID"""
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            return None
        
        # Guests can only access the sessions they were invited to (registered for)
        if user_id:
            user = self.db.query(User).filter(User.id == user_id).first()
            if user and user.role == "guest":
                registration = self.db.query(SessionRegistration).filter(
                    and_(
                        SessionRegistration.session_id == session_id,
                        SessionRegistration.user_id == user_id
                    )
                ).first()
                if not registration:
                    return None
        
        # Update status based on date/time if needed
        calculated_status = self._calculate_session_status(session)
        if session.status != calculated_status:
            session.status = calculated_status
            session.updated_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(session)
        
        if include_details:
            return self._session_to_dict(session, include_details=True, user_id=user_id, include_ratings=include_ratings)
        return self._session_to_dict(session, user_id=user_id, include_ratings=include_ratings)
    
    def create_session(self, data: CreateSessionRequest, created_by: str) -> SessionResponse:
        """Create a new session (Admin only)"""
        # Get count of active members at creation time
        active_members_count = self.db.query(User).filter(
            User.status == "active",
            User.role != "guest"
        ).count()
        
        session = Session(
            title=data.title,
            description=data.description,
            theme=data.theme,
            type=data.type,
            date=data.date,
            start_time=data.startTime,
            end_time=data.endTime,
            location_id=data.locationId,
            is_online=data.isOnline,
            max_participants=data.maxParticipants,
            active_members_at_creation=active_members_count,  # Store active members count at creation
            status="upcoming"  # Default, will be recalculated below
        )
        
        # Add objectives
        if data.objectives:
            for idx, obj in enumerate(data.objectives):
                session.objectives.append(
                    SessionObjective(
                        objective=obj,
                        order_index=idx
                    )
                )
        
        # Calculate initial status based on date/time
        session.status = self._calculate_session_status(session)
        
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        
        # Invalidate caches
        self._invalidate_cache()
        
        return self._session_to_dict(session, user_id=created_by)
    
    def update_session(
        self,
        session_id: str,
        data: UpdateSessionRequest,
        user_id: Optional[str] = None
    ) -> Optional[SessionResponse]:
        """Update session (Admin only)"""
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            return None
        
        if data.title is not None:
            session.title = data.title
        if data.description is not None:
            session.description = data.description
        if data.theme is not None:
            session.theme = data.theme
        if data.type is not None:
            session.type = data.type
        if data.date is not None:
            session.date = data.date
        if data.startTime is not None:
            session.start_time = data.startTime
        if data.endTime is not None:
            session.end_time = data.endTime
        if data.isOnline is not None:
            session.is_online = data.isOnline
        if data.maxParticipants is not None:
            session.max_participants = data.maxParticipants
        
        # Update status based on date/time (unless explicitly set)
        if data.status is not None:
            # If status is explicitly provided, use it
            session.status = data.status
        else:
            # Otherwise, calculate status based on date/time
            calculated_status = self._calculate_session_status(session)
            session.status = calculated_status
        
        # Handle location
        if data.locationId is not None:
            session.location_id = data.locationId
        
        # Update objectives
        if data.objectives is not None:
            # Delete existing objectives
            self.db.query(SessionObjective).filter(
                SessionObjective.session_id == session_id
            ).delete()
            # Add new objectives
            for idx, obj in enumerate(data.objectives):
                session.objectives.append(
                    SessionObjective(
                        objective=obj,
                        order_index=idx
                    )
                )
        
        session.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(session)
        
        # Invalidate caches
        self._invalidate_cache()
        
        return self._session_to_dict(session, user_id=user_id)
    
    def cancel_session(self, session_id: str) -> Optional[SessionResponse]:
        """Cancel a session by setting status to cancelled"""
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            return None
        
        session.status = "cancelled"
        session.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(session)
        
        # Invalidate caches
        self._invalidate_cache()
        
        return self._session_to_dict(session)
    
    def delete_session(self, session_id: str) -> bool:
        """Delete session (Admin only)"""
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            return False
        
        self.db.delete(session)
        self.db.commit()
        
        # Invalidate caches
        self._invalidate_cache()
        
        return True

    def send_session_rating_reminder_for_session(self, session_id: str) -> Optional[dict]:
        """
        Send rating reminder emails for a single session.
        - Only allowed once per session (uses Session.rating_reminder_sent flag).
        - Only sessions with status 'completed' are considered.
        - Only users who attended and have not yet rated are notified.
        """
        from app.models.user import User

        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            return None

        # Only for completed sessions
        if session.status != "completed":
            return {"alreadySent": False, "invalidStatus": True}

        # Ensure we only send once
        if getattr(session, "rating_reminder_sent", False):
            return {"alreadySent": True}

        regs = self.db.query(SessionRegistration).filter(
            and_(
                SessionRegistration.session_id == session.id,
                SessionRegistration.attended.is_(True),
                SessionRegistration.rating.is_(None),
            )
        ).all()

        if not regs:
            # No one to notify, but mark as sent to avoid repeated calls
            session.rating_reminder_sent = True
            self.db.commit()
            return {
                "alreadySent": False,
                "emailsSent": 0,
                "emailsFailed": 0,
                "attendeesWithoutRating": 0,
            }

        session_date_str = session.date.strftime("%d/%m/%Y") if session.date else ""

        users = []
        for reg in regs:
            user = self.db.query(User).filter(User.id == reg.user_id).first()
            if user and user.status == "active":
                users.append(user)

        sent = BulkEmailService().send_to_each(
            "session_rating_reminder",
            users,
            lambda mail, user: mail.send_session_rating_reminder_email(
                to_email=user.email,
                to_name=f"{user.first_name} {user.last_name}".strip() or user.email,
                session_title=session.title,
                session_date=session_date_str,
                session_id=str(session.id),
            ),
        )
        emails_sent, emails_failed = sent.sent, sent.failed

        session.rating_reminder_sent = True
        self.db.commit()

        return {
            "alreadySent": False,
            "emailsSent": emails_sent,
            "emailsFailed": emails_failed,
            "attendeesWithoutRating": len(regs),
        }
    
    def _registration_count(self, session_id) -> int:
        """Registered people, read on session_registrations (app and on_site). The EM never
        writes public.sessions (EB), so the v1 counter sessions.registered is not used."""
        return self.db.query(SessionRegistration).filter(SessionRegistration.session_id == session_id).count()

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

        count = self._registration_count(session.id)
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

    def set_attendance(self, session_id: str, user_id: str, attended: bool) -> bool:
        """Admin: mark or unmark a user's attendance for a session.
        If marking present and user is not registered, creates a registration automatically."""
        registration = self.db.query(SessionRegistration).filter(
            and_(
                SessionRegistration.session_id == session_id,
                SessionRegistration.user_id == user_id
            )
        ).first()
        
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            return False
        
        # If no registration exists and we're marking as attended, create one
        if not registration:
            if attended:
                # Create new registration with attended=True
                registration = SessionRegistration(
                    session_id=session_id,
                    user_id=user_id,
                    attended=True
                )
                self.db.add(registration)
                # Update registered count
                session.registered += 1
            else:
                # Can't mark absent someone who didn't register
                return False
        else:
            # Update existing registration
            registration.attended = attended
        
        # Recalculate attendance_rate for the session
        total_regs = self.db.query(SessionRegistration).filter(
            SessionRegistration.session_id == session_id
        ).count()
        attended_count = self.db.query(SessionRegistration).filter(
            and_(
                SessionRegistration.session_id == session_id,
                SessionRegistration.attended.is_(True)
            )
        ).count()
        
        if total_regs > 0:
            session.attendance_rate = (attended_count / total_regs) * 100
        else:
            session.attendance_rate = None
        
        self.db.commit()
        self._invalidate_cache()
        return True
    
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
        if not registration or not registration.attended:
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

    def _average_grade(self, session_id) -> Optional[float]:
        value = self.db.query(func.avg(SessionRegistration.rating)).filter(
            SessionRegistration.session_id == session_id, SessionRegistration.rating.isnot(None)
        ).scalar()
        return round(float(value), 2) if value is not None else None

    def create_work_groups(
        self,
        session_id: str,
        data: WorkGroupCreateRequest
    ) -> List[WorkGroupResponse]:
        """Create work groups for a session"""
        # Get registered users
        registrations = self.db.query(SessionRegistration).filter(
            SessionRegistration.session_id == session_id
        ).all()
        
        if not registrations:
            return []
        
        user_ids = [reg.user_id for reg in registrations]
        
        # Delete existing groups
        self.db.query(WorkGroup).filter(
            WorkGroup.session_id == session_id
        ).delete()
        self.db.commit()
        
        # Create groups
        colors = ["primary", "accent", "secondary", "success"]
        groups = []
        
        for i in range(data.numberOfGroups):
            letter = string.ascii_uppercase[i]
            color = colors[i % len(colors)]
            
            group = WorkGroup(
                session_id=session_id,
                name=f"Groupe {letter}",
                letter=letter,
                color=color
            )
            self.db.add(group)
            groups.append(group)
        
        self.db.flush()  # Get group IDs
        
        # Assign users to groups
        if data.isRandom:
            random.shuffle(user_ids)
        
        for idx, user_id in enumerate(user_ids):
            group_index = idx % data.numberOfGroups
            if data.assignments and str(user_id) in data.assignments:
                group_index = data.assignments[str(user_id)]
            
            member = WorkGroupMember(
                work_group_id=groups[group_index].id,
                user_id=user_id,
                is_leader=(idx % data.numberOfGroups == 0)  # First user in group is leader
            )
            self.db.add(member)
        
        self.db.commit()
        
        # Return groups with members
        return self.get_session_groups(session_id)
    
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
                    members.append({
                        "id": str(user.id),
                        "name": f"{user.first_name} {user.last_name}",
                        "avatar": user.avatar_url,
                        "isLeader": member.is_leader
                    })
            
            result.append(WorkGroupResponse(
                id=str(group.id),
                name=group.name,
                letter=group.letter,
                color=group.color,
                members=members
            ))
        
        return result
    
    def _session_to_dict(self, session: Session, include_details: bool = False, user_id: Optional[str] = None, include_ratings: bool = False) -> SessionResponse:
        """Convert Session model to SessionResponse"""
        # Check if user is registered for this session
        is_registered = False
        user_registration = None
        if user_id:
            user_registration = self.db.query(SessionRegistration).filter(
                and_(
                    SessionRegistration.session_id == session.id,
                    SessionRegistration.user_id == user_id
                )
            ).first()
            is_registered = user_registration is not None
        
        # Handle location from relationship
        location = None
        if session.location:
            location = {
                "id": str(session.location.id),
                "name": session.location.name,
                "address": session.location.address,
                "instructions": session.location.instructions,
                "latitude": float(session.location.latitude) if session.location.latitude is not None else None,
                "longitude": float(session.location.longitude) if session.location.longitude is not None else None,
                "googlePlaceId": session.location.google_place_id
            }
        
        registered = self._registration_count(session.id)
        result = SessionResponse(
            id=str(session.id),
            title=session.title,
            description=session.description,
            theme=session.theme,
            type=session.type,
            date=session.date.isoformat() if session.date else None,
            startTime=session.start_time.strftime("%H:%M") if session.start_time else None,
            endTime=session.end_time.strftime("%H:%M") if session.end_time else None,
            locationId=str(session.location_id) if session.location_id else None,
            location=location,
            isOnline=session.is_online,
            maxParticipants=session.max_participants,
            objectives=[obj.objective for obj in sorted(session.objectives, key=lambda x: x.order_index)] if session.objectives else [],
            registered=registered,
            status=session.status,
            attendanceRate=float(session.attendance_rate) if session.attendance_rate else None,
            averageGrade=self._average_grade(session.id),
            duration=session.duration,
            isRegistered=is_registered,
            placesRemaining=max(session.max_participants - registered, 0),
            registrationOpen=registration_is_open(session),
            isFull=registered >= session.max_participants,
            createdAt=session.created_at.isoformat() if session.created_at else None,
            updatedAt=session.updated_at.isoformat() if session.updated_at else None
        )
        
        if result.isFull:
            result.fullMessage = get_parameter(self.db, "seances", "message_seance_complete")

        if include_details:
            # Add work groups, polls, resources, attendants
            result = SessionDetailResponse(**result.model_dump())
            result.workGroups = [self._group_to_dict(g) for g in session.work_groups]
            
            # Get polls for this session
            from app.models.poll import Poll
            polls = self.db.query(Poll).filter(Poll.session_id == session.id).all()
            result.polls = [self._poll_to_dict(p) for p in polls]
            
            # Get resources for this session (only approved resources)
            from app.models.resource import Resource
            resources = self.db.query(Resource).filter(
                and_(
                    Resource.session_id == session.id,
                    Resource.status == "approved"
                )
            ).order_by(Resource.created_at.desc()).all()
            result.resources = [self._resource_to_dict(r) for r in resources]
            
            # Get attendants (registered users)
            attendants = []
            registrations = self.db.query(SessionRegistration).filter(
                SessionRegistration.session_id == session.id
            ).order_by(SessionRegistration.registered_at).all()
            
            # Find current user's registration for their rating
            user_rating = None
            # Use the top-level user_registration if available, otherwise find it from registrations
            if user_id and not user_registration:
                user_registration = next(
                    (reg for reg in registrations if str(reg.user_id) == user_id),
                    None
                )
            if user_registration and user_registration.rating is not None:
                user_rating = {
                    "rating": user_registration.rating,
                    "comment": user_registration.comment,
                    "attended": user_registration.attended
                }
            
            for registration in registrations:
                user = self.db.query(User).filter(User.id == registration.user_id).first()
                if user:
                    attendant_data = {
                        "id": str(user.id),
                        "firstName": user.first_name,
                        "lastName": user.last_name,
                        "name": f"{user.first_name} {user.last_name}",
                        "avatar": user.avatar_url,
                        "attended": registration.attended
                    }
                    attendants.append(attendant_data)
            
            result.attendants = attendants
            
            # Build ratings list for admins
            ratings = []
            if include_ratings:
                # Opinions are anonymous (EM-020): rating and comment only, never the
                # author, in a shuffled order so the list cannot be matched to the attendants.
                rated = [r for r in registrations if r.rating is not None]
                random.shuffle(rated)
                for registration in rated:
                    ratings.append({
                        "rating": registration.rating,
                        "comment": registration.comment,
                    })
            
            # Add user's own rating and admin ratings to result
            result_dict = result.model_dump()
            if user_rating:
                result_dict["userRating"] = user_rating
            deadline = rating_deadline(session)
            result_dict["ratingOpen"] = rating_is_open(session)
            result_dict["ratingDeadline"] = deadline.isoformat() if deadline else None
            if include_ratings:
                result_dict["ratings"] = ratings
                result_dict["totalRatings"] = len(ratings)
                result_dict["ratingReminderSent"] = getattr(session, "rating_reminder_sent", False)
            
            # Add attended field for the current user (if registered)
            if user_registration:
                result_dict["attended"] = user_registration.attended
            else:
                result_dict["attended"] = None
            
            # Recreate result with all fields
            if True:  # always the detail schema here (ratingOpen, ratingDeadline)
                result = SessionDetailResponse(**result_dict)
        
        return result
    
    def _group_to_dict(self, group: WorkGroup) -> dict:
        """Convert WorkGroup to dict"""
        return {
            "id": str(group.id),
            "name": group.name,
            "letter": group.letter,
            "color": group.color,
            "members": [
                {
                    "id": str(m.user.id),
                    "name": f"{m.user.first_name} {m.user.last_name}",
                    "avatar": m.user.avatar_url,
                    "isLeader": m.is_leader
                }
                for m in group.members
            ]
        }
    
    def _poll_to_dict(self, poll) -> dict:
        """Convert Poll to dict for session detail"""
        from app.models.poll import PollQuestion, PollOption
        
        # Get all questions and their options
        questions = self.db.query(PollQuestion).filter(
            PollQuestion.poll_id == poll.id
        ).order_by(PollQuestion.order_index).all()
        
        # Build questions list with options
        questions_list = []
        for question in questions:
            options = self.db.query(PollOption).filter(
                    PollOption.question_id == question.id
            ).order_by(PollOption.order_index).all()
            
            questions_list.append({
                "id": str(question.id),
                "question": question.question,
                "description": question.description,
                "singleResponse": question.single_response,
                "orderIndex": question.order_index,
                "options": [
                    {
                        "id": str(opt.id),
                        "label": opt.label,
                        "votes": opt.votes,
                        "percentage": float(opt.percentage) if opt.percentage else 0.0,
                        "color": opt.color,
                        "orderIndex": opt.order_index
                    }
                    for opt in options
                ]
            })
        
        # Use first question text and singleResponse for backward compatibility
        first_question_text = questions_list[0]["question"] if questions_list else poll.title
        first_question_single_response = questions_list[0]["singleResponse"] if questions_list else True
        
        return {
            "id": str(poll.id),
            "title": poll.title,
            "question": first_question_text,  # For backward compatibility
            "description": poll.description,
            "status": poll.status,
            "totalResponses": poll.total_responses,
            "resultsVisibility": poll.results_visibility,
            "anonymous": poll.anonymous,
            "singleResponse": first_question_single_response,  # From first question for backward compatibility
            "startDate": poll.start_date.isoformat() if poll.start_date else None,
            "endDate": poll.end_date.isoformat() if poll.end_date else None,
            "daysLeft": poll.days_left,
            "questions": questions_list,  # New: full questions structure
            "options": questions_list[0]["options"] if questions_list else [],  # For backward compatibility
            "createdAt": poll.created_at.isoformat() if poll.created_at else None,
            "updatedAt": poll.updated_at.isoformat() if poll.updated_at else None
        }
    
    def _resource_to_dict(self, resource) -> dict:
        """Convert Resource to dict for session detail"""
        return {
            "id": str(resource.id),
            "title": resource.title,
            "description": resource.description,
            "type": resource.type,
            "link": resource.link,
            "folderDescription": resource.folder_description,
            "category": resource.category,
            "sessionId": str(resource.session_id) if resource.session_id else None,
            "status": resource.status,
            "reviewedBy": str(resource.reviewed_by) if resource.reviewed_by else None,
            "reviewedAt": resource.reviewed_at.isoformat() if resource.reviewed_at else None,
            "reviewNotes": resource.review_notes,
            "filePath": resource.file_path,
            "fileSize": resource.file_size,
            "createdAt": resource.created_at.isoformat() if resource.created_at else None,
            "updatedAt": resource.updated_at.isoformat() if resource.updated_at else None
        }
