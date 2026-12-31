"""Blocks of the member home page (EM-025): active polls and latest resources.

Read at each call, without cache: votes come from public.poll_votes (no counter kept by
the EM), resources are those published by the commissions (EM-021).
"""
from typing import Dict, List
from uuid import UUID

from sqlalchemy import and_, distinct, func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.poll import Poll, PollOption, PollQuestion, PollVote
from app.models.resource import Resource
from app.services.session_status import paris_now


def _member_votes(db: Session, poll_ids, user_id) -> Dict[str, Dict[str, List[Dict]]]:
    """The member's votes on these polls, by poll then by question."""
    by_poll: Dict[str, Dict[str, List[Dict]]] = {}
    if not poll_ids or not user_id:
        return by_poll
    user_uuid = UUID(user_id) if isinstance(user_id, str) else user_id
    votes = db.query(PollVote).join(PollOption).filter(
        and_(PollVote.poll_id.in_(poll_ids), PollVote.user_id == user_uuid)
    ).options(joinedload(PollVote.option)).all()
    for vote in votes:
        by_poll.setdefault(str(vote.poll_id), {}).setdefault(str(vote.question_id), []).append({
            "optionId": str(vote.option_id),
            "optionLabel": vote.option.label if vote.option else None,
            "votedAt": vote.voted_at.isoformat() if vote.voted_at else None,
        })
    return by_poll


def _first_question_vote(poll: Poll, votes: Dict[str, List[Dict]]):
    """The member's vote on the first question: one vote, or the list for several answers."""
    if not poll.questions:
        return None
    first = poll.questions[0]
    chosen = votes.get(str(first.id))
    if not chosen:
        return None
    return chosen[0] if first.single_response else chosen


def _poll_card(poll: Poll, unique_voters: int, total_members: int, votes, today) -> Dict:
    participation = None
    if total_members > 0 and unique_voters > 0:
        participation = float((unique_voters / total_members) * 100)
    return {
        "id": str(poll.id),
        "title": poll.title,
        "question": poll.questions[0].question if poll.questions else None,
        "status": poll.status,
        "totalResponses": unique_voters,
        "totalMembers": total_members,
        "participation": participation,
        "daysLeft": (poll.end_date - today).days if poll.end_date else None,
        "userVote": _first_question_vote(poll, votes) if votes is not None else None,
        "hasVoted": votes is not None,
    }


def active_polls(db: Session, user_id: str, total_members: int) -> List[Dict]:
    """Polls open today (status active, between start and end date, Paris time), with the
    member's vote on the first question and the participation read from poll_votes."""
    today = paris_now().date()
    polls = db.query(Poll).options(
        joinedload(Poll.questions).joinedload(PollQuestion.options),
    ).filter(
        Poll.status == "active",
        Poll.start_date <= today,
        or_(Poll.end_date.is_(None), Poll.end_date >= today),
    ).order_by(Poll.created_at.desc()).all()
    poll_ids = [p.id for p in polls]
    votes_by_poll = _member_votes(db, poll_ids, user_id)
    voter_counts = {
        str(poll_id): count
        for poll_id, count in db.query(PollVote.poll_id, func.count(distinct(PollVote.user_id)))
        .filter(PollVote.poll_id.in_(poll_ids)).group_by(PollVote.poll_id).all()
    }
    return [
        _poll_card(poll, voter_counts.get(str(poll.id), 0), total_members, votes_by_poll.get(str(poll.id)), today)
        for poll in polls
    ]


def recent_resources(db: Session, limit: int = 5) -> List[Dict]:
    """Latest published resources, with their session and kind (EM-021)."""
    resources = (
        db.query(Resource)
        .options(joinedload(Resource.session))
        .filter(Resource.status == "approved")
        .order_by(Resource.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": str(resource.id),
            "title": resource.title,
            "type": resource.type,
            "kind": resource.kind,
            "category": resource.category,
            "link": resource.link,
            "sessionId": str(resource.session_id) if resource.session_id else None,
            "sessionTitle": resource.session.title if resource.session else None,
            "createdAt": resource.created_at.isoformat() if resource.created_at else None,
        }
        for resource in resources
    ]
