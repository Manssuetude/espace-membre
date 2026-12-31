"""Blocks of the member home page (EM-025): active polls and latest resources.

Read at each call, without cache: votes come from public.poll_votes (no counter kept by
the EM), resources are those published by the commissions (EM-021).
"""
from typing import Dict, List

from sqlalchemy import and_, distinct, func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.poll import Poll, PollOption, PollQuestion, PollVote
from app.models.resource import Resource
from app.services.session_status import paris_now


def active_polls(db: Session, user_id: str, total_members: int) -> List[Dict]:
    """Polls open today (status active, between start and end date, Paris time), with the
    member's vote on the first question and the participation read from poll_votes."""
    # Active polls (status: 'active')
    # Eager load questions, options, and votes to avoid N+1 queries
    today = paris_now().date()
    active_polls = db.query(Poll).options(
        joinedload(Poll.questions).joinedload(PollQuestion.options),
    ).filter(
        Poll.status == "active",
        Poll.start_date <= today,
        or_(Poll.end_date.is_(None), Poll.end_date >= today),
    ).order_by(Poll.created_at.desc()).all()

    # Get all poll IDs for batch user vote lookup (keep as UUIDs for query)
    poll_ids = [p.id for p in active_polls]

    # Batch query all user votes for these polls
    user_votes_by_poll = {}
    if poll_ids and user_id:
        # Convert user_id to UUID if it's a string
        from uuid import UUID as UUIDType
        user_uuid = UUIDType(user_id) if isinstance(user_id, str) else user_id

        user_votes = db.query(PollVote).join(PollOption).filter(
            and_(
                PollVote.poll_id.in_(poll_ids),
                PollVote.user_id == user_uuid
            )
        ).options(
            joinedload(PollVote.option)
        ).all()

        # Group votes by poll_id and question_id
        for vote in user_votes:
            poll_id_str = str(vote.poll_id)
            question_id_str = str(vote.question_id)
            if poll_id_str not in user_votes_by_poll:
                user_votes_by_poll[poll_id_str] = {}
            if question_id_str not in user_votes_by_poll[poll_id_str]:
                user_votes_by_poll[poll_id_str][question_id_str] = []
            user_votes_by_poll[poll_id_str][question_id_str].append({
                "optionId": str(vote.option_id),
                "optionLabel": vote.option.label if vote.option else None,
                "votedAt": vote.voted_at.isoformat() if vote.voted_at else None
            })

    # Calculate total members once

    # Batch calculate unique voters for all polls at once
    voter_counts = db.query(
        PollVote.poll_id,
        func.count(distinct(PollVote.user_id)).label('voter_count')
    ).filter(
        PollVote.poll_id.in_(poll_ids)
    ).group_by(PollVote.poll_id).all()

    voter_counts_dict = {str(poll_id): count for poll_id, count in voter_counts}

    # Build polls list
    active_polls_list = []
    for poll in active_polls:
        poll_id_str = str(poll.id)

        # Get unique voters count from batch query
        unique_voters = voter_counts_dict.get(poll_id_str, 0)

        # Calculate participation
        participation = None
        if total_members > 0 and unique_voters > 0:
            participation = float((unique_voters / total_members) * 100)

        # Get user's vote for this poll (first question only for dashboard)
        user_vote = None
        if poll_id_str in user_votes_by_poll and poll.questions:
            first_question_id = str(poll.questions[0].id)
            if first_question_id in user_votes_by_poll[poll_id_str]:
                votes = user_votes_by_poll[poll_id_str][first_question_id]
                if votes:
                    first_question = poll.questions[0]
                    if first_question.single_response:
                        user_vote = votes[0] if votes else None
                    else:
                        user_vote = votes

        # Calculate days left
        days_left = None
        if poll.end_date:
            days_left = (poll.end_date - today).days

        # Get first question text for display
        first_question_text = poll.questions[0].question if poll.questions else None

        active_polls_list.append({
            "id": poll_id_str,
            "title": poll.title,
            "question": first_question_text,
            "status": poll.status,
            "totalResponses": unique_voters,
            "totalMembers": total_members,
            "participation": participation,
            "daysLeft": days_left,
            "userVote": user_vote,
            "hasVoted": poll_id_str in user_votes_by_poll,
        })
    return active_polls_list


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
