"""What the API returns for a session (EM-088): response schemas with camelCase aliases and the
functions that build them from the models. Nothing here writes.

The nested parts (location, work groups, polls, resources, attendants, ratings) are typed
schemas, dumped with their aliases into the dicts that SessionResponse and
SessionDetailResponse carry, so the answers stay exactly the same.
"""
import random
from typing import List, Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from sqlalchemy import and_, func
from sqlalchemy.orm import Session as DbSession

from app.models.session import Session, SessionRegistration
from app.models.user import User
from app.schemas.session import SessionDetailResponse, SessionResponse
from app.services.em_parameters import get_parameter
from app.services.presence import is_present, present_pairs, registration_is_present
from app.services.session_cancellations import cancellation_reason
from app.services.session_status import CANCELLED, session_status


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    def out(self) -> dict:
        return self.model_dump(by_alias=True)


class LocationOut(_Camel):
    id: str
    name: Optional[str] = None
    address: Optional[str] = None
    instructions: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    google_place_id: Optional[str] = None


class GroupMemberOut(_Camel):
    id: str
    name: str
    avatar: Optional[str] = None
    is_leader: Optional[bool] = None


class WorkGroupOut(_Camel):
    id: str
    name: str
    letter: str
    color: str
    members: List[GroupMemberOut]


class SessionPollOptionOut(_Camel):
    id: str
    label: str
    votes: Optional[int] = None
    percentage: float
    color: Optional[str] = None
    order_index: Optional[int] = None


class SessionPollQuestionOut(_Camel):
    id: str
    question: str
    description: Optional[str] = None
    single_response: Optional[bool] = None
    order_index: Optional[int] = None
    options: List[SessionPollOptionOut]


class SessionPollOut(_Camel):
    """A poll in the session detail. question, singleResponse and options repeat the first
    question, for the older screens."""

    id: str
    title: str
    question: str
    description: Optional[str] = None
    status: str
    total_responses: Optional[int] = None
    results_visibility: Optional[str] = None
    anonymous: Optional[bool] = None
    single_response: Optional[bool] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    days_left: Optional[int] = None
    questions: List[SessionPollQuestionOut]
    options: List[SessionPollOptionOut]
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class SessionResourceOut(_Camel):
    id: str
    title: str
    description: Optional[str] = None
    type: str
    link: Optional[str] = None
    folder_description: Optional[str] = None
    category: Optional[str] = None
    session_id: Optional[str] = None
    status: str
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None
    review_notes: Optional[str] = None
    file_path: Optional[str] = None
    file_size: Optional[int] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class AttendantOut(_Camel):
    id: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    name: str
    avatar: Optional[str] = None
    attended: bool


class UserRatingOut(_Camel):
    rating: int
    comment: Optional[str] = None
    attended: bool


class RatingOut(_Camel):
    """An anonymous opinion (EM-020): never the author."""

    rating: int
    comment: Optional[str] = None


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def _str(value) -> Optional[str]:
    return str(value) if value else None


# ---------------------------------------------------------------- counts, read on registrations


def registration_count(db: DbSession, session_id) -> int:
    """Registered people, read on session_registrations (app and on_site). The EM never
    writes public.sessions (EB), so the v1 counter sessions.registered is not used."""
    return db.query(SessionRegistration).filter(SessionRegistration.session_id == session_id).count()


def attendance_rate(db: DbSession, session_id, registered: int) -> Optional[float]:
    """Share of the registered people marked present, computed at read time: the EM no
    longer writes sessions.attendance_rate."""
    if registered == 0:
        return None
    attended = db.query(SessionRegistration).filter(
        SessionRegistration.session_id == session_id, registration_is_present()
    ).count()
    return round(attended / registered * 100, 2) if attended else None


def average_grade(db: DbSession, session_id) -> Optional[float]:
    value = db.query(func.avg(SessionRegistration.rating)).filter(
        SessionRegistration.session_id == session_id, SessionRegistration.rating.isnot(None)
    ).scalar()
    return round(float(value), 2) if value is not None else None


# ---------------------------------------------------------------- nested parts


def location_out(location) -> Optional[dict]:
    if not location:
        return None
    return LocationOut(
        id=str(location.id),
        name=location.name,
        address=location.address,
        instructions=location.instructions,
        latitude=float(location.latitude) if location.latitude is not None else None,
        longitude=float(location.longitude) if location.longitude is not None else None,
        google_place_id=location.google_place_id,
    ).out()


def _group_member(user: User, is_leader) -> GroupMemberOut:
    return GroupMemberOut(
        id=str(user.id), name=f"{user.first_name} {user.last_name}", avatar=user.avatar_url, is_leader=is_leader
    )


def group_member_out(user: User, is_leader) -> dict:
    return _group_member(user, is_leader).out()


def work_group_out(group) -> dict:
    return WorkGroupOut(
        id=str(group.id),
        name=group.name,
        letter=group.letter,
        color=group.color,
        members=[_group_member(m.user, m.is_leader) for m in group.members],
    ).out()


def _option_out(option) -> SessionPollOptionOut:
    return SessionPollOptionOut(
        id=str(option.id),
        label=option.label,
        votes=option.votes,
        percentage=float(option.percentage) if option.percentage else 0.0,
        color=option.color,
        order_index=option.order_index,
    )


def session_poll_out(db: DbSession, poll) -> dict:
    from app.models.poll import PollOption, PollQuestion

    questions = []
    for question in db.query(PollQuestion).filter(PollQuestion.poll_id == poll.id).order_by(PollQuestion.order_index):
        options = db.query(PollOption).filter(PollOption.question_id == question.id).order_by(PollOption.order_index)
        questions.append(SessionPollQuestionOut(
            id=str(question.id),
            question=question.question,
            description=question.description,
            single_response=question.single_response,
            order_index=question.order_index,
            options=[_option_out(option) for option in options],
        ))
    first = questions[0] if questions else None
    return SessionPollOut(
        id=str(poll.id),
        title=poll.title,
        question=first.question if first else poll.title,
        description=poll.description,
        status=poll.status,
        total_responses=poll.total_responses,
        results_visibility=poll.results_visibility,
        anonymous=poll.anonymous,
        single_response=first.single_response if first else True,
        start_date=_iso(poll.start_date),
        end_date=_iso(poll.end_date),
        days_left=poll.days_left,
        questions=questions,
        options=first.options if first else [],
        created_at=_iso(poll.created_at),
        updated_at=_iso(poll.updated_at),
    ).out()


def session_resource_out(resource) -> dict:
    return SessionResourceOut(
        id=str(resource.id),
        title=resource.title,
        description=resource.description,
        type=resource.type,
        link=resource.link,
        folder_description=resource.folder_description,
        category=resource.category,
        session_id=_str(resource.session_id),
        status=resource.status,
        reviewed_by=_str(resource.reviewed_by),
        reviewed_at=_iso(resource.reviewed_at),
        review_notes=resource.review_notes,
        file_path=resource.file_path,
        file_size=resource.file_size,
        created_at=_iso(resource.created_at),
        updated_at=_iso(resource.updated_at),
    ).out()


# ---------------------------------------------------------------- the session


def _user_registration(db: DbSession, session, user_id):
    if not user_id:
        return None
    return db.query(SessionRegistration).filter(
        and_(SessionRegistration.session_id == session.id, SessionRegistration.user_id == user_id)
    ).first()


def session_response(db: DbSession, session: Session, registration=None) -> SessionResponse:
    """The session as listed: computed status, seats and the member's registration."""
    registered = registration_count(db, session.id)
    status = session_status(session)
    from app.services.session_service import registration_is_open

    result = SessionResponse(
        id=str(session.id),
        title=session.title,
        description=session.description,
        theme=session.theme,
        type=session.type,
        date=_iso(session.date),
        startTime=session.start_time.strftime("%H:%M") if session.start_time else None,
        endTime=session.end_time.strftime("%H:%M") if session.end_time else None,
        locationId=_str(session.location_id),
        location=location_out(session.location),
        isOnline=session.is_online,
        maxParticipants=session.max_participants,
        objectives=[o.objective for o in sorted(session.objectives, key=lambda o: o.order_index)],
        registered=registered,
        status=status,
        attendanceRate=attendance_rate(db, session.id, registered),
        # EB-025: read only for a cancelled session (none for a v1 admin cancellation).
        cancellationReason=cancellation_reason(db, session.id) if status == CANCELLED else None,
        averageGrade=average_grade(db, session.id),
        duration=session.duration,
        isRegistered=registration is not None,
        placesRemaining=max(session.max_participants - registered, 0),
        registrationOpen=registration_is_open(session),
        isFull=registered >= session.max_participants,
        createdAt=_iso(session.created_at),
        updatedAt=_iso(session.updated_at),
    )
    if result.isFull:
        result.fullMessage = get_parameter(db, "seances", "message_seance_complete")
    return result


def _attendants(db: DbSession, session, registrations, present) -> List[dict]:
    attendants = []
    for registration in registrations:
        user = db.query(User).filter(User.id == registration.user_id).first()
        if user:
            attendants.append(AttendantOut(
                id=str(user.id),
                first_name=user.first_name,
                last_name=user.last_name,
                name=f"{user.first_name} {user.last_name}",
                avatar=user.avatar_url,
                attended=(str(session.id), str(registration.user_id)) in present,
            ).out())
    return attendants


def _anonymous_ratings(registrations) -> List[dict]:
    """Rating and comment only, never the author, in a shuffled order so the list cannot be
    matched to the attendants (EM-020)."""
    rated = [r for r in registrations if r.rating is not None]
    random.shuffle(rated)
    return [RatingOut(rating=r.rating, comment=r.comment).out() for r in rated]


def _rating_fields(db: DbSession, session, registration, present, registrations, include_ratings) -> dict:
    from app.services.session_service import rating_deadline, rating_is_open

    fields = {}
    if registration and registration.rating is not None:
        fields["userRating"] = UserRatingOut(
            rating=registration.rating,
            comment=registration.comment,
            attended=(str(session.id), str(registration.user_id)) in present,
        ).out()
    deadline = rating_deadline(session)
    fields["ratingOpen"] = rating_is_open(session)
    fields["ratingDeadline"] = _iso(deadline)
    if include_ratings:
        ratings = _anonymous_ratings(registrations)
        fields.update(ratings=ratings, totalRatings=len(ratings),
                      ratingReminderSent=getattr(session, "rating_reminder_sent", False))
    fields["attended"] = is_present(db, session.id, registration.user_id) if registration else None
    return fields


def session_detail_response(
    db: DbSession, session: Session, user_id: Optional[str] = None, include_ratings: bool = False
) -> SessionDetailResponse:
    """The session page: work groups, polls, approved resources, attendants and opinions."""
    from app.models.poll import Poll
    from app.models.resource import Resource

    registration = _user_registration(db, session, user_id)
    result = session_response(db, session, registration).model_dump()
    registrations = db.query(SessionRegistration).filter(
        SessionRegistration.session_id == session.id
    ).order_by(SessionRegistration.registered_at).all()
    present = present_pairs(db, [(r.session_id, r.user_id) for r in registrations])
    resources = db.query(Resource).filter(
        and_(Resource.session_id == session.id, Resource.status == "approved")
    ).order_by(Resource.created_at.desc()).all()
    result.update(
        workGroups=[work_group_out(g) for g in session.work_groups],
        polls=[session_poll_out(db, p) for p in db.query(Poll).filter(Poll.session_id == session.id).all()],
        resources=[session_resource_out(r) for r in resources],
        attendants=_attendants(db, session, registrations, present),
        **_rating_fields(db, session, registration, present, registrations, include_ratings),
    )
    return SessionDetailResponse(**result)


def session_out(db: DbSession, session: Session, user_id: Optional[str] = None) -> SessionResponse:
    return session_response(db, session, _user_registration(db, session, user_id))
