from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func, text
from typing import Optional, List
from datetime import datetime, date, time, timezone, timedelta
import random

from app.models.session import Session, SessionRegistration
from app.models.work_group import WorkGroup
from app.models.user import User
from app.schemas.session import (
    SessionResponse,
    SessionDetailResponse,
    WorkGroupResponse
)
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache, dashboard_cache
from app.services.em_parameters import get_parameter
from app.services.session_cancellations import cancellation_reason
from app.services.presence import is_present, present_pairs, registration_is_present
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
        
        if status and status != "all":
            # Computed status (Paris time), never the stored column (EM-016).
            query = query.filter(status_is(status)) if status in STATUSES else query.filter(False)
        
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
        
        result = PaginatedResponse(
            data=[self._session_to_dict(s, user_id=user_id) for s in sessions],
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
            result = self._session_to_dict(session, include_details=True, user_id=user_id, include_ratings=include_ratings)
            if is_guest:
                # The session and its resources only: no work groups, polls nor attendants.
                result.workGroups, result.polls, result.attendants = [], [], []
            return result
        return self._session_to_dict(session, user_id=user_id, include_ratings=include_ratings)
    
    def _registration_count(self, session_id) -> int:
        """Registered people, read on session_registrations (app and on_site). The EM never
        writes public.sessions (EB), so the v1 counter sessions.registered is not used."""
        return self.db.query(SessionRegistration).filter(SessionRegistration.session_id == session_id).count()

    def _attendance_rate(self, session_id, registered: int) -> Optional[float]:
        """Share of the registered people marked present, computed at read time: the EM no
        longer writes sessions.attendance_rate."""
        if registered == 0:
            return None
        attended = self.db.query(SessionRegistration).filter(
            SessionRegistration.session_id == session_id, registration_is_present()
        ).count()
        return round(attended / registered * 100, 2) if attended else None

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

    def _average_grade(self, session_id) -> Optional[float]:
        value = self.db.query(func.avg(SessionRegistration.rating)).filter(
            SessionRegistration.session_id == session_id, SessionRegistration.rating.isnot(None)
        ).scalar()
        return round(float(value), 2) if value is not None else None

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
        status = session_status(session)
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
            status=status,
            attendanceRate=self._attendance_rate(session.id, registered),
            # EB-025: read only for a cancelled session (none for a v1 admin cancellation).
            cancellationReason=cancellation_reason(self.db, session.id) if status == CANCELLED else None,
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
            present = present_pairs(self.db, [(r.session_id, r.user_id) for r in registrations])
            if user_registration and user_registration.rating is not None:
                user_rating = {
                    "rating": user_registration.rating,
                    "comment": user_registration.comment,
                    "attended": (str(session.id), str(user_registration.user_id)) in present,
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
                        "attended": (str(session.id), str(registration.user_id)) in present,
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
                result_dict["attended"] = is_present(self.db, session.id, user_registration.user_id)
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
