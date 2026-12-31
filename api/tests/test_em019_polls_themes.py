"""EM-019: answer a poll once and anonymously, within a week; propose a theme.

Polls, their questions and options are written by the EB: the EM writes poll_votes only
and counts the results on it. The member's id stays in poll_votes (one answer each) but
never appears in what the API returns.
"""
import json
import uuid
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.cache import list_cache
from app.models.poll import Poll, PollOption, PollQuestion, PollVote
from app.models.theme import Theme, ThemeProposalWindow
from tests.conftest import auth_headers, make_user, test_engine


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def make_poll(db, start=None, end=None, status="active"):
    poll = Poll(
        id=uuid.uuid4(),
        title="Sondage de test",
        status=status,
        results_visibility="realtime",
        anonymous=True,
        start_date=start or date.today(),
        end_date=end,
    )
    db.add(poll)
    db.flush()
    question = PollQuestion(id=uuid.uuid4(), poll_id=poll.id, question="Quel format ?", single_response=True)
    db.add(question)
    db.flush()
    options = [
        PollOption(id=uuid.uuid4(), question_id=question.id, label=label, order_index=i)
        for i, label in enumerate(("Atelier", "Conférence"))
    ]
    db.add_all(options)
    db.commit()
    return poll, question, options


def vote(client, member, poll, question, option):
    return client.post(
        f"/api/v1/polls/{poll.id}/vote",
        json={"votes": [{"questionId": str(question.id), "optionId": str(option.id)}]},
        headers=auth_headers(member),
    )


def poll_of(client, member, poll):
    response = client.get(f"/api/v1/polls/{poll.id}", headers=auth_headers(member))
    assert response.status_code == 200, response.text
    return response.json()["data"]


def votes_in_db(db, poll):
    db.expire_all()
    return db.query(PollVote).filter(PollVote.poll_id == poll.id).count()


# ---------------------------------------------------------------- polls


def test_answer_is_recorded_and_a_second_one_refused(client, db):
    member = make_user(db)
    poll, question, options = make_poll(db)
    assert poll_of(client, member, poll)["myState"] == "answer"

    assert vote(client, member, poll, question, options[0]).status_code == 200
    assert poll_of(client, member, poll)["myState"] == "answered"

    again = vote(client, member, poll, question, options[1])
    assert again.status_code == 409
    assert votes_in_db(db, poll) == 1
    row = db.query(PollVote).filter(PollVote.poll_id == poll.id).one()
    assert row.option_id == options[0].id  # the first answer is kept, not changed


def test_results_have_no_visible_link_with_the_member(client, db):
    voter = make_user(db)
    voter.first_name, voter.last_name = "Toto", "Votant"
    db.commit()
    reader = make_user(db)
    poll, question, options = make_poll(db)
    assert vote(client, voter, poll, question, options[1]).status_code == 200

    data = poll_of(client, reader, poll)
    text_of = json.dumps(data)
    assert "voters" not in data or not data["voters"]
    assert str(voter.id) not in text_of and "Votant" not in text_of
    counts = {o["label"]: (o["votes"], o["percentage"]) for o in data["questions"][0]["options"]}
    assert counts == {"Atelier": (0, 0.0), "Conférence": (1, 100.0)}
    assert data["totalResponses"] == 1

    # Even a v1 admin does not get the names any more.
    admin = make_user(db, role="super_admin")
    assert "Votant" not in json.dumps(poll_of(client, admin, poll))


def test_voting_never_writes_the_tables_of_the_eb(client, db):
    member = make_user(db)
    poll, question, options = make_poll(db)
    snapshot = text(
        "SELECT p.status, p.total_responses, p.participation, p.updated_at, o.votes, o.percentage"
        " FROM polls p JOIN poll_questions q ON q.poll_id = p.id JOIN poll_options o ON o.question_id = q.id"
        " WHERE p.id = :id ORDER BY o.order_index"
    )
    with test_engine.connect() as connection:
        before = connection.execute(snapshot, {"id": poll.id}).all()
    assert vote(client, member, poll, question, options[0]).status_code == 200
    with test_engine.connect() as connection:
        assert connection.execute(snapshot, {"id": poll.id}).all() == before


def test_one_week_to_answer_without_an_end_date(client, db):
    member = make_user(db)
    open_poll, q1, o1 = make_poll(db, start=date.today() - timedelta(days=7))
    late_poll, q2, o2 = make_poll(db, start=date.today() - timedelta(days=8))

    assert poll_of(client, member, open_poll)["deadline"] == date.today().isoformat()
    assert vote(client, member, open_poll, q1, o1[0]).status_code == 200

    assert poll_of(client, member, late_poll)["myState"] == "closed"
    response = vote(client, member, late_poll, q2, o2[0])
    assert response.status_code == 400 and "fermé" in response.json()["detail"]
    assert votes_in_db(db, late_poll) == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": "completed"},
        {"status": "draft"},
        {"end": date.today() - timedelta(days=1)},
        {"start": date.today() + timedelta(days=1)},
    ],
)
def test_closed_poll_refuses_the_answer(client, db, kwargs):
    member = make_user(db)
    poll, question, options = make_poll(db, **kwargs)
    assert vote(client, member, poll, question, options[0]).status_code == 400
    assert votes_in_db(db, poll) == 0


def test_two_options_on_a_single_choice_question_are_refused(client, db):
    member = make_user(db)
    poll, question, options = make_poll(db)
    response = client.post(
        f"/api/v1/polls/{poll.id}/vote",
        json={"votes": [{"questionId": str(question.id), "optionIds": [str(o.id) for o in options]}]},
        headers=auth_headers(member),
    )
    assert response.status_code == 400
    assert votes_in_db(db, poll) == 0


# ---------------------------------------------------------------- themes


def make_window(db, open_=True):
    now = datetime.utcnow()
    window = ThemeProposalWindow(
        id=uuid.uuid4(),
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=1) if open_ else now - timedelta(hours=1),
        is_active=True,
    )
    db.add(window)
    db.commit()
    return window


def propose(client, member):
    return client.post(
        "/api/v1/themes",
        json={"title": "La confiance", "description": "Peut-on faire confiance sans preuve ?"},
        headers=auth_headers(member),
    )


def test_theme_proposal_when_proposals_are_open(client, db):
    member = make_user(db)
    window = make_window(db)
    response = propose(client, member)
    assert response.status_code == 200, response.text
    theme = db.query(Theme).filter(Theme.submitted_by == member.id).one()
    assert theme.status == "pending" and theme.window_id == window.id


def test_theme_proposals_closed(client, db):
    member = make_user(db)
    make_window(db, open_=False)
    status = client.get("/api/v1/themes/window/status", headers=auth_headers(member)).json()["data"]
    assert status["isOpen"] is False
    response = propose(client, member)
    assert response.status_code == 400 and "fermée" in response.json()["detail"]
    assert db.query(Theme).filter(Theme.submitted_by == member.id).count() == 0
