"""What the API returns for a poll (EM-088): the functions that build PollResponse, its
questions and options, and the member's own vote, from the models. Nothing here writes.

Two ways to count, kept as they were:
- the list reads the v1 counters of poll_options, hidden while the results are hidden;
- the detail counts on poll_votes (EM-019) and always shows the results.
"""
from datetime import date
from typing import Dict, List, Optional, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from sqlalchemy import and_, func
from sqlalchemy.orm import Session as DbSession, joinedload

from app.models.poll import Poll, PollVote
from app.models.user import User
from app.schemas.poll import PollOptionResponse, PollQuestionResponse, PollResponse

# {question_id: [votes of the member, oldest first]}
VotesByQuestion = Dict[str, List[PollVote]]


class UserVoteOut(BaseModel):
    """One option chosen by the member, in userVote."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    option_id: str
    option_label: str
    voted_at: Optional[str] = None


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def total_members(db: DbSession) -> int:
    """Active people who are not guests, the base of the participation."""
    return db.query(User).filter(User.status == "active", User.role != "guest").count()


def participation(unique_voters: int, members: int) -> Optional[float]:
    if members > 0 and unique_voters > 0:
        return float((unique_voters / members) * 100)
    return None


def user_votes(db: DbSession, poll_ids, user_id) -> Dict[str, VotesByQuestion]:
    """The member's votes on these polls, by poll then by question."""
    if not user_id or not poll_ids:
        return {}
    user_uuid = UUID(user_id) if isinstance(user_id, str) else user_id
    votes = db.query(PollVote).options(joinedload(PollVote.option)).filter(
        and_(PollVote.poll_id.in_(poll_ids), PollVote.user_id == user_uuid)
    ).order_by(PollVote.voted_at).all()
    by_poll: Dict[str, VotesByQuestion] = {}
    for vote in votes:
        by_poll.setdefault(str(vote.poll_id), {}).setdefault(str(vote.question_id), []).append(vote)
    return by_poll


def user_vote_out(question, votes: List[PollVote]) -> Optional[Union[dict, List[dict]]]:
    """One vote for a single-answer question, the list of votes otherwise, None if none."""
    if not votes:
        return None
    chosen = [
        UserVoteOut(option_id=str(v.option.id), option_label=v.option.label, voted_at=_iso(v.voted_at)).model_dump(
            by_alias=True
        )
        for v in (votes[:1] if question.single_response else votes)
        if v.option
    ]
    if question.single_response:
        return chosen[0] if chosen else None
    return chosen


def _question_out(question, options: List[PollOptionResponse], user_vote) -> PollQuestionResponse:
    return PollQuestionResponse(
        id=str(question.id),
        question=question.question,
        description=question.description,
        singleResponse=question.single_response,
        orderIndex=question.order_index,
        options=options,
        userVote=user_vote,
    )


def _ordered(items):
    return sorted(items, key=lambda x: x.order_index)


def results_shown(poll: Poll, today: date) -> bool:
    """In the list: the results show in real time, or once the poll is closed or over."""
    is_over = poll.end_date is not None and poll.end_date < today
    return poll.results_visibility == "realtime" or poll.status == "completed" or is_over


def list_questions(poll: Poll, votes: VotesByQuestion, user_id, today: date) -> List[PollQuestionResponse]:
    """Questions of a listed poll, counted on the v1 counters of poll_options."""
    if not poll.questions:
        return []
    shown = results_shown(poll, today)
    questions = []
    for question in _ordered(poll.questions):
        options = [
            PollOptionResponse(
                id=str(opt.id),
                label=opt.label,
                votes=opt.votes if shown else 0,
                percentage=float(opt.percentage) if (shown and opt.percentage) else 0.0,
                color=opt.color,
                orderIndex=opt.order_index,
            )
            for opt in _ordered(question.options)
        ]
        user_vote = user_vote_out(question, votes.get(str(question.id), [])) if user_id else None
        questions.append(_question_out(question, options, user_vote))
    return questions


def list_poll_response(poll: Poll, unique_voters: int, members: int, questions, today: date) -> PollResponse:
    return PollResponse(
        id=str(poll.id),
        title=poll.title,
        description=poll.description,
        status=poll.status,
        totalResponses=unique_voters,
        totalMembers=members,
        participation=participation(unique_voters, members),
        resultsVisibility=poll.results_visibility,
        anonymous=poll.anonymous,
        startDate=_iso(poll.start_date),
        endDate=_iso(poll.end_date),
        daysLeft=(poll.end_date - today).days if poll.end_date else None,
        questions=questions,
        createdAt=_iso(poll.created_at),
        updatedAt=_iso(poll.updated_at),
    )


def detail_questions(db: DbSession, poll: Poll, user_id) -> List[PollQuestionResponse]:
    """Questions of the poll page, counted on poll_votes (EM-019), never on the v1 counters of
    poll_options: the EM no longer writes polls nor poll_options (EB)."""
    votes = user_votes(db, [poll.id], user_id).get(str(poll.id), {}) if poll.questions else {}
    option_counts = dict(
        db.query(PollVote.option_id, func.count(PollVote.id))
        .filter(PollVote.poll_id == poll.id).group_by(PollVote.option_id).all()
    )
    question_voters = dict(
        db.query(PollVote.question_id, func.count(func.distinct(PollVote.user_id)))
        .filter(PollVote.poll_id == poll.id).group_by(PollVote.question_id).all()
    )
    questions = []
    for question in _ordered(poll.questions):
        voters = question_voters.get(question.id, 0)
        options = [
            PollOptionResponse(
                id=str(opt.id),
                label=opt.label,
                votes=option_counts.get(opt.id, 0),
                percentage=round(option_counts.get(opt.id, 0) * 100 / voters, 2) if voters else 0.0,
                color=opt.color,
                orderIndex=opt.order_index,
            )
            for opt in _ordered(question.options)
        ]
        user_vote = user_vote_out(question, votes.get(str(question.id), [])) if user_id else None
        questions.append(_question_out(question, options, user_vote))
    return questions


def detail_poll_response(db: DbSession, poll: Poll, user_id, deadline, my_state: str) -> PollResponse:
    """The poll page, with the state for the member (EM-019): answer, answered or closed."""
    unique_voters = db.query(func.count(func.distinct(PollVote.user_id))).filter(
        PollVote.poll_id == poll.id
    ).scalar() or 0
    members = total_members(db)
    return PollResponse(
        id=str(poll.id),
        title=poll.title,
        description=poll.description,
        status=poll.status,
        totalResponses=unique_voters,  # unique voters, not votes
        totalMembers=members,
        participation=participation(unique_voters, members),
        resultsVisibility=poll.results_visibility,
        anonymous=poll.anonymous,
        startDate=_iso(poll.start_date),
        endDate=_iso(poll.end_date),
        daysLeft=poll.days_left,
        deadline=_iso(deadline),
        myState=my_state,
        questions=detail_questions(db, poll, user_id),
        createdAt=_iso(poll.created_at),
        updatedAt=_iso(poll.updated_at),
    )
