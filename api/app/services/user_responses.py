"""The full user schema (EM-088): UserResponse and its histories, built from the models, for
the member's own /me and the v1 admin only. Other members get MemberPublicProfile
(app/services/member_directory.py, EM-009). Nothing here writes.

The histories are typed schemas with camelCase aliases, dumped into the dicts that
UserResponse carries, so the answers stay exactly the same. A history is None (not an empty
list) when there is nothing to show.
"""
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from sqlalchemy import and_, func
from sqlalchemy.orm import Session as DbSession, joinedload

from app.models.feedback import Feedback
from app.models.poll import Poll, PollQuestion, PollVote
from app.models.session import Session, SessionRegistration
from app.models.theme import Theme
from app.models.user import User
from app.schemas.user import UserResponse
from app.services.presence import present_pairs, registration_is_present
from app.services.session_status import COMPLETED, session_status, status_is


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    def out(self) -> dict:
        return self.model_dump(by_alias=True)


class ChoiceOut(_Camel):
    option_id: str
    option_label: str


class PollHistoryOut(_Camel):
    poll_id: str
    poll_title: str
    poll_question: str
    voted_at: Optional[str] = None
    all_choices: List[ChoiceOut]
    user_choices: List[ChoiceOut]


class FeedbackHistoryOut(_Camel):
    id: str
    category: Optional[str] = None
    type: Optional[str] = None
    subject: Optional[str] = None
    message: Optional[str] = None
    anonymous: Optional[bool] = None
    status: Optional[str] = None
    rating: Optional[int] = None
    session_id: Optional[str] = None
    submitted_at: Optional[str] = None


class AttendanceHistoryOut(_Camel):
    session_id: str
    session_title: str
    session_date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    status: str
    registered_at: Optional[str] = None
    attended: bool
    rating: Optional[int] = None
    comment: Optional[str] = None


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def _hms(value) -> Optional[str]:
    return value.strftime("%H:%M:%S") if value else None


# ---------------------------------------------------------------- counts


def _completed_attended(db: DbSession):
    """Registrations to a completed session the member actually attended."""
    return db.query(SessionRegistration).join(Session, SessionRegistration.session_id == Session.id).filter(
        and_(status_is(COMPLETED), registration_is_present())
    )


def sessions_count(db: DbSession, user_id) -> int:
    return _completed_attended(db).filter(SessionRegistration.user_id == user_id).count()


def sessions_counts(db: DbSession, user_ids) -> Dict[str, int]:
    """sessions_count for several users, in one query."""
    if not user_ids:
        return {}
    rows = db.query(SessionRegistration.user_id, func.count(SessionRegistration.id)).join(
        Session, SessionRegistration.session_id == Session.id
    ).filter(
        and_(SessionRegistration.user_id.in_(user_ids), status_is(COMPLETED), registration_is_present())
    ).group_by(SessionRegistration.user_id).all()
    return {str(user_id): count for user_id, count in rows}


# ---------------------------------------------------------------- histories


def _poll_entry(poll: Poll, vote) -> dict:
    """The entry of a poll: every option of every question, and the member's first vote."""
    questions = sorted(poll.questions, key=lambda q: q.order_index)
    options = [opt for q in questions for opt in sorted(q.options, key=lambda o: o.order_index)]
    return {
        "poll_id": str(poll.id),
        "poll_title": poll.title,
        "poll_question": questions[0].question if questions else poll.title,
        "voted_at": vote.voted_at,
        "all_choices": [ChoiceOut(option_id=str(o.id), option_label=o.label) for o in options],
        "user_choices": [],
        "chosen": set(),
    }


def poll_history(db: DbSession, user: User) -> Optional[List[dict]]:
    """The polls the member answered, newest vote first, with the options they chose."""
    votes = db.query(PollVote).options(joinedload(PollVote.poll), joinedload(PollVote.option)).filter(
        PollVote.user_id == user.id
    ).order_by(PollVote.voted_at.desc()).all()
    if not votes:
        return None
    polls = {
        str(p.id): p
        for p in db.query(Poll).options(joinedload(Poll.questions).joinedload(PollQuestion.options)).filter(
            Poll.id.in_(list({v.poll_id for v in votes}))
        ).all()
    }
    entries: Dict[str, dict] = {}
    for vote in votes:
        poll_id = str(vote.poll_id)
        entry = entries.get(poll_id)
        if entry is None:
            if poll_id not in polls:
                continue
            entry = entries[poll_id] = _poll_entry(polls[poll_id], vote)
        elif vote.voted_at and (entry["voted_at"] is None or vote.voted_at < entry["voted_at"]):
            entry["voted_at"] = vote.voted_at  # earliest vote of the poll
        if vote.option and str(vote.option.id) not in entry["chosen"]:
            entry["chosen"].add(str(vote.option.id))
            entry["user_choices"].append(ChoiceOut(option_id=str(vote.option.id), option_label=vote.option.label))
    return [
        PollHistoryOut(
            poll_id=e["poll_id"],
            poll_title=e["poll_title"],
            poll_question=e["poll_question"],
            voted_at=_iso(e["voted_at"]),
            all_choices=e["all_choices"],
            user_choices=e["user_choices"],
        ).out()
        for e in entries.values()
    ]


def feedbacks_history(db: DbSession, user: User) -> Optional[List[dict]]:
    feedbacks = db.query(Feedback).filter(Feedback.submitted_by == user.id).order_by(
        Feedback.submitted_at.desc()
    ).all()
    if not feedbacks:
        return None
    return [
        FeedbackHistoryOut(
            id=str(f.id),
            category=f.category,
            type=f.type,
            subject=f.subject,
            message=f.message,
            anonymous=f.anonymous,
            status=f.status,
            rating=f.rating,
            session_id=str(f.session_id) if f.session_id else None,
            submitted_at=_iso(f.submitted_at),
        ).out()
        for f in feedbacks
    ]


def attendance_history(db: DbSession, user: User) -> Optional[List[dict]]:
    registrations = db.query(SessionRegistration).options(joinedload(SessionRegistration.session)).filter(
        SessionRegistration.user_id == user.id
    ).order_by(SessionRegistration.registered_at.desc()).all()
    if not registrations:
        return None
    present = present_pairs(db, [(r.session_id, r.user_id) for r in registrations])
    return [
        AttendanceHistoryOut(
            session_id=str(r.session.id),
            session_title=r.session.title,
            session_date=_iso(r.session.date),
            start_time=_hms(r.session.start_time),
            end_time=_hms(r.session.end_time),
            status=session_status(r.session),
            registered_at=_iso(r.registered_at),
            attended=(str(r.session_id), str(r.user_id)) in present,
            rating=r.rating,
            comment=r.comment,
        ).out()
        for r in registrations
        if r.session
    ]


# ---------------------------------------------------------------- the user


def v2_profile_fields(user: User) -> Dict:
    """Full v2 profile (EM-009): for the member's own /me and the v1 admin only."""
    return {
        "personalEmail": user.personal_email,
        "birthDate": _iso(user.birth_date),
        "emergencyContact": user.emergency_contact,
        "jobTitle": user.job_title,
        "links": user.links,
        "cvUrl": user.cv_url,
        "directoryVisibility": user.directory_visibility,
    }


def user_response(user: User, sessions: int, feedbacks: int = 0, themes: int = 0, **extra) -> UserResponse:
    return UserResponse(
        id=str(user.id),
        email=user.email,
        firstName=user.first_name,
        lastName=user.last_name,
        name=f"{user.first_name} {user.last_name}".strip(),
        phone=user.phone,
        address=user.address,
        postalCode=user.postal_code,
        city=user.city,
        bio=user.bio,
        avatar=user.avatar_url,
        role=user.role,
        status=user.status,
        sessionsCount=sessions,
        feedbacksCount=feedbacks,
        themesCount=themes,
        memberSince=_iso(user.member_since),
        createdAt=_iso(user.created_at),
        updatedAt=_iso(user.updated_at),
        lastLogin=_iso(user.last_login),
        **extra,
    )


def full_user_response(db: DbSession, user: User, include_history: bool = False) -> UserResponse:
    """The user with their counts, v2 profile and, on request, their histories."""
    histories = {}
    if include_history:
        histories = {
            "pollHistory": poll_history(db, user),
            "feedbacksHistory": feedbacks_history(db, user),
            "sessionAttendanceHistory": attendance_history(db, user),
        }
    return user_response(
        user,
        sessions_count(db, user.id),
        db.query(Feedback).filter(Feedback.submitted_by == user.id).count(),
        db.query(Theme).filter(Theme.submitted_by == user.id).count(),
        **histories,
        **v2_profile_fields(user),
    )
