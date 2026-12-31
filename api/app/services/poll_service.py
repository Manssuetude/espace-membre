from sqlalchemy.orm import Session, joinedload
from sqlalchemy import and_, or_, func, text
from typing import Optional
from datetime import date, timedelta

from app.models.poll import Poll, PollQuestion, PollVote
from app.models.user import User
from app.models.session import Session
from app.schemas.poll import PollResponse, SingleVoteResponse, VoteRequest, VoteResponse
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache, dashboard_cache
from app.services.poll_responses import (
    detail_poll_response,
    list_poll_response,
    list_questions,
    total_members,
    user_votes,
)


class PollAnswerRefused(Exception):
    """An answer to a poll is refused (EM-019), with the message shown."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class PollService:
    def __init__(self, db: Session):
        self.db = db
    
    def _invalidate_cache(self):
        """Invalidate all poll-related caches"""
        list_cache.invalidate_pattern("polls_list")
        dashboard_cache.invalidate_pattern("member_dashboard")
        dashboard_cache.invalidate_pattern("admin_dashboard")
    
    def _audience(self, user_id: Optional[str]):
        """(is_guest, is_member, ids of the sessions the person is registered for)."""
        from app.models.session import SessionRegistration

        user = self.db.query(User).filter(User.id == user_id).first() if user_id else None
        is_guest = bool(user and user.role == "guest")
        is_member = bool(user and user.role == "member")
        session_ids = []
        if is_guest or is_member:
            registrations = self.db.query(SessionRegistration).filter(SessionRegistration.user_id == user_id).all()
            session_ids = [str(reg.session_id) for reg in registrations]
        return is_guest, is_member, session_ids

    @staticmethod
    def _visible_to(query, is_guest: bool, is_member: bool, session_ids):
        """Guests see the polls of their sessions; members the polls without a session and
        those of the sessions they are registered for. None: nothing to show."""
        if is_guest:
            return query.filter(Poll.session_id.in_(session_ids)) if session_ids else None
        if is_member:
            if session_ids:
                return query.filter(or_(Poll.session_id.is_(None), Poll.session_id.in_(session_ids)))
            return query.filter(Poll.session_id.is_(None))
        return query

    def get_polls(
        self,
        status: Optional[str] = None,
        page: int = 1,
        limit: int = 10,
        user_id: Optional[str] = None
    ) -> PaginatedResponse[PollResponse]:
        """Get all polls with filtering and pagination"""
        is_guest, is_member, session_ids = self._audience(user_id)
        cache_key = f"polls_list_status:{status or 'all'}_page:{page}_limit:{limit}_user:{user_id or ''}_guest:{is_guest}_member:{is_member}"
        cached_data = list_cache.get(cache_key)
        if cached_data is not None:
            return cached_data

        query = self._visible_to(self.db.query(Poll), is_guest, is_member, session_ids)
        if query is None:
            return PaginatedResponse(data=[], total=0, page=page, limit=limit, totalPages=0)
        if status and status != "all":
            query = query.filter(Poll.status == status)

        total = query.count()
        polls = query.options(
            joinedload(Poll.questions).joinedload(PollQuestion.options)
        ).order_by(Poll.created_at.desc()).offset((page - 1) * limit).limit(limit).all()

        members = total_members(self.db)
        poll_ids = [p.id for p in polls]
        voter_counts = {}
        if poll_ids:
            voter_counts = {
                str(poll_id): count
                for poll_id, count in self.db.query(PollVote.poll_id, func.count(func.distinct(PollVote.user_id)))
                .filter(PollVote.poll_id.in_(poll_ids)).group_by(PollVote.poll_id).all()
            }
        votes_by_poll = user_votes(self.db, poll_ids, user_id)
        today = date.today()
        result = PaginatedResponse(
            data=[
                list_poll_response(
                    poll, voter_counts.get(str(poll.id), 0), members,
                    list_questions(poll, votes_by_poll.get(str(poll.id), {}), user_id, today), today,
                )
                for poll in polls
            ],
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit
        )
        list_cache.set(cache_key, result)
        return result

    def get_poll_by_id(self, poll_id: str, user_id: Optional[str] = None) -> Optional[PollResponse]:
        """Get poll by ID with options, votes, and voters"""
        poll = self.db.query(Poll).filter(Poll.id == poll_id).first()
        if not poll:
            return None
        
        # Check if user is a guest - guests can only access polls from their sessions
        from app.models.user import User
        from app.models.session import SessionRegistration
        if user_id:
            user = self.db.query(User).filter(User.id == user_id).first()
            if user and user.role == "guest":
                # Check if poll is from a session the guest is registered for
                if poll.session_id:
                    registration = self.db.query(SessionRegistration).filter(
                        and_(
                            SessionRegistration.session_id == poll.session_id,
                            SessionRegistration.user_id == user_id
                        )
                    ).first()
                    if not registration:
                        return None  # Guest not registered for this poll's session
        
        # Polls are always anonymous (EM-019): never the list of voters, whoever asks.
        answered = bool(user_id) and self.has_answered(poll.id, user_id)
        my_state = "answered" if answered else ("answer" if self.poll_is_open(poll) else "closed")
        return detail_poll_response(self.db, poll, user_id, self.poll_deadline(poll), my_state)
    
    # A member has one week to answer a poll without an end date (EM-019).
    ANSWER_WINDOW = timedelta(days=7)

    def poll_deadline(self, poll: Poll) -> Optional[date]:
        """Last day to answer: end_date, or one week after start_date."""
        if poll.end_date:
            return poll.end_date
        return poll.start_date + self.ANSWER_WINDOW if poll.start_date else None

    def poll_is_open(self, poll: Poll, today: Optional[date] = None) -> bool:
        today = today or date.today()
        deadline = self.poll_deadline(poll)
        return (
            poll.status == "active"
            and (poll.start_date is None or poll.start_date <= today)
            and (deadline is None or today <= deadline)
        )

    def has_answered(self, poll_id, user_id) -> bool:
        return self.db.query(PollVote.id).filter(PollVote.poll_id == poll_id, PollVote.user_id == user_id).first() is not None

    def _checked_votes(self, poll: Poll, data: VoteRequest, user_id: str):
        """(rows to insert, answers) for the votes sent, or None when a question or an option
        does not belong to the poll, a question comes twice, or a single-answer question
        gets several options."""
        from app.models.poll import PollOption

        to_insert, responses, seen_questions = [], [], set()
        for vote_data in data.votes:
            question = self.db.query(PollQuestion).filter(
                PollQuestion.id == vote_data.questionId, PollQuestion.poll_id == poll.id
            ).first()
            if not question or str(question.id) in seen_questions:
                return None
            seen_questions.add(str(question.id))
            option_ids = vote_data.optionIds or ([vote_data.optionId] if vote_data.optionId else [])
            if not option_ids or len(set(option_ids)) != len(option_ids):
                return None
            if question.single_response and len(option_ids) > 1:
                return None
            options = self.db.query(PollOption).filter(
                PollOption.id.in_(option_ids), PollOption.question_id == question.id
            ).all()
            if len(options) != len(option_ids):
                return None
            to_insert += [
                PollVote(poll_id=poll.id, question_id=question.id, option_id=o.id, user_id=user_id) for o in options
            ]
            responses.append(SingleVoteResponse(
                questionId=str(question.id),
                optionId=option_ids[0] if question.single_response else None,
                optionIds=None if question.single_response else option_ids,
            ))
        return to_insert, responses

    def vote_on_poll(
        self,
        poll_id: str,
        data: VoteRequest,
        user_id: str
    ) -> Optional[VoteResponse]:
        """
        Answer a poll, once (EM-019).

        Refused (PollAnswerRefused) when the poll is closed (status, start or deadline) or
        the member already answered. Returns None when a question or an option does not
        belong to the poll. Only poll_votes is written: polls and poll_options belong to the
        EB, results are counted on poll_votes. The member's id stays in poll_votes (one
        answer each) but is never shown in the results.
        """
        poll = self.db.query(Poll).filter(Poll.id == poll_id).first()
        if not poll:
            return None
        if not self.poll_is_open(poll):
            raise PollAnswerRefused("Ce sondage est fermé.")

        # Serializes the answers of one member to one poll (double click, two devices).
        self.db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"poll:{poll_id}:{user_id}"},
        )
        if self.has_answered(poll.id, user_id):
            raise PollAnswerRefused("Vous avez déjà répondu à ce sondage.", 409)

        checked = self._checked_votes(poll, data, user_id)
        if checked is None:
            return None
        to_insert, responses = checked
        if not responses:
            return None

        self.db.add_all(to_insert)
        self.db.commit()
        self._invalidate_cache()
        return VoteResponse(message="Votes enregistrés avec succès", pollId=str(poll.id), votes=responses)
