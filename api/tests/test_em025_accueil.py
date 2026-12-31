"""EM-025: the member home page, plugged on what exists now and read without cache.
- next sessions: ongoing and upcoming, status computed in Paris time (EM-016);
- active polls: open today, votes read from poll_votes (no counter kept by the EM);
- latest resources: published by the commissions (EM-021), with their session;
- quick actions that depend on the member's rights.
Fictitious data only.
"""
import uuid
from datetime import date, datetime, timedelta

from app.models.poll import PollVote
from app.models.resource import Resource
from app.models.session import Session as SessionModel
from app.services.session_service import SESSION_TIMEZONE
from tests.conftest import auth_headers, make_user
from tests.test_em019_polls_themes import make_poll
from tests.test_em021_ressources import make_publisher, publish


def now_paris():
    return datetime.now(SESSION_TIMEZONE).replace(tzinfo=None)


def make_session(db, start, hours=2, status="upcoming", title="Séance"):
    session = SessionModel(id=uuid.uuid4(), title=title, type="workshop", date=start.date(), start_time=start.time(),
                           end_time=(start + timedelta(hours=hours)).time(), max_participants=30, status=status)
    db.add(session)
    db.commit()
    return session


def home(client, user):
    response = client.get("/api/v1/dashboard/member", headers=auth_headers(user))
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_next_sessions_are_ongoing_and_upcoming_only(client, db):
    member = make_user(db)
    ongoing = make_session(db, now_paris() - timedelta(hours=1), hours=3, title="En cours")
    upcoming = make_session(db, now_paris() + timedelta(days=2), title="À venir")
    make_session(db, now_paris() - timedelta(days=2), title="Passée", status="upcoming")  # stored status ignored
    make_session(db, now_paris() + timedelta(days=3), title="Annulée", status="cancelled")

    sessions = home(client, member)["upcomingSessions"]
    assert [(s["title"], s["status"]) for s in sessions] == [("En cours", "ongoing"), ("À venir", "upcoming")]
    assert {s["id"] for s in sessions} == {str(ongoing.id), str(upcoming.id)}


def test_active_polls_are_those_open_today_with_votes_from_poll_votes(client, db):
    member, other = make_user(db), make_user(db)
    today = date.today()
    open_poll, question, options = make_poll(db, start=today - timedelta(days=1), end=today + timedelta(days=3))
    make_poll(db, start=today - timedelta(days=10), end=today - timedelta(days=1))  # ended
    make_poll(db, start=today + timedelta(days=2))  # not started
    make_poll(db, status="draft")
    db.add(PollVote(poll_id=open_poll.id, question_id=question.id, option_id=options[0].id, user_id=other.id))
    db.commit()

    polls = home(client, member)["activePolls"]
    assert [p["id"] for p in polls] == [str(open_poll.id)]
    assert polls[0]["totalResponses"] == 1 and polls[0]["hasVoted"] is False and polls[0]["daysLeft"] == 3

    db.add(PollVote(poll_id=open_poll.id, question_id=question.id, option_id=options[1].id, user_id=member.id))
    db.commit()
    polls = home(client, member)["activePolls"]  # no cache: read again at once
    assert polls[0]["totalResponses"] == 2 and polls[0]["hasVoted"] is True
    assert polls[0]["userVote"]["optionId"] == str(options[1].id)


def test_latest_resources_show_a_publication_at_once_with_its_session(client, db):
    member, publisher = make_user(db), make_publisher(db)
    session = make_session(db, now_paris() - timedelta(days=3), title="La liberté")
    db.add(Resource(id=uuid.uuid4(), title="Proposition v1", description="x", type="file",
                    link="https://example.com/v1", status="pending", session_id=session.id))
    db.commit()
    assert home(client, member)["recentResources"] == []

    assert publish(client, publisher, session.id, title="Texte de la séance").status_code == 200
    resources = home(client, member)["recentResources"]
    assert [(r["title"], r["kind"], r["sessionTitle"]) for r in resources] == [
        ("Texte de la séance", "session_resource", "La liberté")
    ]
    assert resources[0]["sessionId"] == str(session.id)


def test_quick_actions_follow_the_rights(client, db):
    assert home(client, make_user(db))["quickActions"] == {"canPublishResources": False, "canPublishMinutes": False}
    assert home(client, make_publisher(db))["quickActions"] == {"canPublishResources": True, "canPublishMinutes": False}


def test_a_guest_has_no_home_page(client, db):
    from app.models.session import SessionRegistration

    guest = make_user(db, role="guest")
    session = make_session(db, now_paris() + timedelta(days=2))
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    db.commit()
    assert client.get("/api/v1/dashboard/member", headers=auth_headers(guest)).status_code == 403
