"""EM-088: polls, sessions, users (and the dashboards that use them) answer exactly as before
their conversions become response schemas.

tests/fixtures/em088_reference.json was written from the code before EM-088: the route table
of these domains, and a scenario that calls every route with the HTTP status and JSON of each
answer. Ids become stable tokens (<id1>, <id2>... in order of appearance), dates and times
become markers. Regenerate only for an intended change:  EM088_WRITE=1 pytest tests/test_em088_reference.py
"""
import json
import os
import re
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from app.core.cache import list_cache
from app.main import app
from app.models.attendance import SessionAttendance
from app.models.feedback import Feedback
from app.models.location import Location
from app.models.poll import Poll, PollOption, PollQuestion, PollVote
from app.models.resource import Resource
from app.models.session import Session as SessionModel, SessionObjective, SessionRegistration
from app.models.work_group import WorkGroup, WorkGroupMember
from tests.conftest import auth_headers, make_user

REFERENCE = Path(__file__).parent / "fixtures" / "em088_reference.json"
PREFIXES = ("/api/v1/polls", "/api/v1/sessions", "/api/v1/users", "/api/v1/dashboard")

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
DATETIME = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


class Recorder:
    def __init__(self, client):
        self.client = client
        self.steps = []
        self.ids = {}

    def _normalize(self, value):
        if isinstance(value, dict):
            return {k: "<request>" if k == "request_id" else self._normalize(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self._normalize(v) for v in value]
        if isinstance(value, str):
            value = UUID.sub(lambda m: self.ids.setdefault(m.group(0), f"<id{len(self.ids) + 1}>"), value)
            value = DATETIME.sub("<datetime>", value)
            return DATE.sub("<date>", value)
        return value

    def call(self, label, method, path, user, unordered=False, **kwargs):
        headers = auth_headers(user) if user else {}
        response = self.client.request(method, path, headers=headers, **kwargs)
        try:
            body = response.json()
        except ValueError:
            body = response.text
        if unordered and isinstance(body, dict) and isinstance((body.get("data") or {}).get("data"), list):
            # The list of users has no ORDER BY: compare it sorted by name.
            body["data"]["data"].sort(key=lambda row: row.get("name") or "")
        self.steps.append({"step": label, "status": response.status_code, "body": self._normalize(body)})
        return body.get("data") if isinstance(body, dict) else None


def _route_table():
    return [
        {"path": r.path, "methods": sorted(r.methods), "name": r.name}
        for r in app.routes
        if getattr(r, "path", "").startswith(PREFIXES)
    ]


def _person(db, first, last, role="member", **fields):
    user = make_user(db, role=role, email=f"{first.lower()}@example.com")
    user.first_name, user.last_name = first, last
    for key, value in fields.items():
        setattr(user, key, value)
    db.commit()
    return user


def _world(db):
    admin = _person(db, "Alice", "Admin", role="super_admin")
    toto = _person(db, "Toto", "Durand", phone="0600000000", address="1 rue Fictive", postal_code="75000",
                   city="Paris", bio="Membre de test")
    titi = _person(db, "Titi", "Martin")
    guest = _person(db, "Gus", "Invite", role="guest")
    place = Location(id=uuid.uuid4(), name="Salle A", address="2 rue Fictive", instructions="Sonner",
                     latitude=48.85, longitude=2.35, google_place_id="place-fictif")
    db.add(place)
    db.flush()
    today = date.today()
    past = SessionModel(id=uuid.uuid4(), title="Séance passée", description="Hier", theme="Thème", type="workshop",
                        date=today - timedelta(days=1), start_time=time(18), end_time=time(20), duration="2h",
                        location_id=place.id, max_participants=10, status="upcoming")
    future = SessionModel(id=uuid.uuid4(), title="Séance à venir", type="conference", date=today + timedelta(days=5),
                          start_time=time(19), end_time=time(21), is_online=True, max_participants=2, status="upcoming")
    db.add_all([past, future])
    db.flush()
    db.add_all([
        SessionObjective(id=uuid.uuid4(), session_id=past.id, objective="Deuxième", order_index=1),
        SessionObjective(id=uuid.uuid4(), session_id=past.id, objective="Premier", order_index=0),
        SessionRegistration(session_id=past.id, user_id=toto.id, rating=4, comment="Bien"),
        SessionRegistration(session_id=past.id, user_id=titi.id),
        SessionAttendance(session_id=past.id, user_id=titi.id, method="manual"),
        SessionAttendance(session_id=past.id, user_id=toto.id, method="qr"),
        SessionRegistration(session_id=future.id, user_id=toto.id),
        SessionRegistration(session_id=future.id, user_id=guest.id),
        Feedback(id=uuid.uuid4(), category="Session", type="Suggestion", subject="Horaires", message="Plus tôt",
                 submitted_by=toto.id, rating=4, session_id=past.id),
        Feedback(id=uuid.uuid4(), category="Général", type="Compliment", subject="Merci", message="Bravo",
                 submitted_by=toto.id, anonymous=True, submitted_at=datetime(2026, 1, 2, 10, 0)),
        Resource(id=uuid.uuid4(), title="Support", description="Diapositives", type="file", link="https://exemple.test/a",
                 session_id=past.id, status="approved", file_size=10),
        Resource(id=uuid.uuid4(), title="En attente", description="Non validée", type="video", link="https://exemple.test/b",
                 session_id=past.id, status="pending"),
    ])
    group = WorkGroup(id=uuid.uuid4(), session_id=past.id, name="Groupe A", letter="A", color="primary")
    db.add(group)
    db.flush()
    db.add_all([
        WorkGroupMember(id=uuid.uuid4(), work_group_id=group.id, user_id=toto.id, is_leader=True),
        WorkGroupMember(id=uuid.uuid4(), work_group_id=group.id, user_id=titi.id),
    ])
    polls = []
    for title, session_id, visibility, end in (
        ("Sondage de séance", past.id, "realtime", today + timedelta(days=3)),
        ("Sondage caché", None, "hidden", today + timedelta(days=6)),
        ("Sondage fini", None, "realtime", today - timedelta(days=2)),
    ):
        poll = Poll(id=uuid.uuid4(), title=title, description="Description", status="active",
                    results_visibility=visibility, anonymous=True, start_date=today - timedelta(days=3),
                    end_date=end, session_id=session_id)
        db.add(poll)
        db.flush()
        questions = []
        for index, (text_, single) in enumerate((("Quel format ?", True), ("Quels jours ?", False))):
            question = PollQuestion(id=uuid.uuid4(), poll_id=poll.id, question=text_, single_response=single,
                                    order_index=index)
            db.add(question)
            db.flush()
            options = [PollOption(id=uuid.uuid4(), question_id=question.id, label=label, order_index=i, color="primary")
                       for i, label in enumerate(("Un", "Deux", "Trois"))]
            db.add_all(options)
            db.flush()
            questions.append((question, options))
        polls.append((poll, questions))
    (finished, ((fq, fopts), _)) = polls[2][0], polls[2][1]
    db.add(PollVote(poll_id=finished.id, question_id=fq.id, option_id=fopts[1].id, user_id=titi.id))
    db.commit()
    return admin, toto, titi, guest, past, future, polls


def _scenario(client, db):
    admin, toto, titi, guest, past, future, polls = _world(db)
    r = Recorder(client)
    s, p, u, d = "/api/v1/sessions", "/api/v1/polls", "/api/v1/users", "/api/v1/dashboard"

    # Sessions.
    r.call("sessions member", "GET", s, toto)
    r.call("sessions page", "GET", s, toto, params={"page": 1, "limit": 1})
    r.call("sessions upcoming", "GET", s, titi, params={"status": "upcoming"})
    r.call("sessions admin", "GET", s, admin)
    r.call("sessions guest", "GET", s, guest)
    r.call("session past toto", "GET", f"{s}/{past.id}", toto)
    r.call("session past titi", "GET", f"{s}/{past.id}", titi)
    r.call("session past admin", "GET", f"{s}/{past.id}", admin)
    r.call("session future guest", "GET", f"{s}/{future.id}", guest)
    r.call("session missing", "GET", f"{s}/{uuid.uuid4()}", toto)
    r.call("groups", "GET", f"{s}/{past.id}/groups", titi)
    r.call("register", "POST", f"{s}/{future.id}/register", titi)
    r.call("register full", "POST", f"{s}/{future.id}/register", admin)
    r.call("session future full", "GET", f"{s}/{future.id}", admin)
    r.call("unregister", "DELETE", f"{s}/{future.id}/register", titi)
    r.call("rate", "POST", f"{s}/{past.id}/rate", titi, json={"rating": 5, "comment": "Très bien"})
    r.call("rate twice", "POST", f"{s}/{past.id}/rate", toto, json={"rating": 3})
    r.call("session past after rate", "GET", f"{s}/{past.id}", titi)

    # Polls.
    session_poll, hidden, finished = (poll for poll, _ in polls)
    r.call("polls member", "GET", p, toto)
    r.call("polls active", "GET", p, toto, params={"status": "active"})
    r.call("polls page", "GET", p, toto, params={"page": 2, "limit": 1})
    r.call("polls guest", "GET", p, guest)
    r.call("poll detail", "GET", f"{p}/{session_poll.id}", toto)
    r.call("poll hidden detail", "GET", f"{p}/{hidden.id}", toto)
    r.call("poll finished detail", "GET", f"{p}/{finished.id}", titi)
    (q1, o1), (q2, o2) = polls[0][1]
    r.call("vote", "POST", f"{p}/{session_poll.id}/vote", toto, json={"votes": [
        {"questionId": str(q1.id), "optionId": str(o1[0].id)},
        {"questionId": str(q2.id), "optionIds": [str(o2[0].id), str(o2[2].id)]},
    ]})
    r.call("vote twice", "POST", f"{p}/{session_poll.id}/vote", toto, json={"votes": [
        {"questionId": str(q1.id), "optionId": str(o1[1].id)},
    ]})
    r.call("vote bad option", "POST", f"{p}/{session_poll.id}/vote", titi, json={"votes": [
        {"questionId": str(q1.id), "optionId": str(o2[0].id)},
    ]})
    (hq, ho), _ = polls[1][1]
    r.call("vote hidden", "POST", f"{p}/{hidden.id}/vote", titi, json={"votes": [
        {"questionId": str(hq.id), "optionId": str(ho[2].id)},
    ]})
    r.call("poll detail after vote", "GET", f"{p}/{session_poll.id}", titi)
    r.call("polls after votes", "GET", p, titi)
    r.call("session past with poll", "GET", f"{s}/{past.id}", toto)

    # Users.
    r.call("me", "GET", f"{u}/me", toto)
    r.call("me guest", "GET", f"{u}/me", guest)
    r.call("me update", "PATCH", f"{u}/me", toto, json={"bio": "Nouvelle bio", "city": "Lyon"})
    r.call("me visibility", "PATCH", f"{u}/me/directory-visibility", titi, json={"phone": True, "city": True})
    r.call("users member", "GET", u, titi, unordered=True)
    r.call("users search", "GET", u, titi, params={"search": "Toto"}, unordered=True)
    r.call("users admin", "GET", u, admin, unordered=True)
    r.call("users admin role", "GET", u, admin, params={"role": "guest"}, unordered=True)
    r.call("users guest", "GET", u, guest)
    r.call("user detail member", "GET", f"{u}/{toto.id}", titi)
    r.call("user detail admin", "GET", f"{u}/{toto.id}", admin)
    r.call("user missing", "GET", f"{u}/{uuid.uuid4()}", admin)
    created = r.call("user create", "POST", u, admin, json={
        "email": "nouveau@example.com", "firstName": "Nouveau", "lastName": "Membre", "role": "member",
    })
    r.call("user create twice", "POST", u, admin, json={
        "email": "nouveau@example.com", "firstName": "Nouveau", "lastName": "Membre",
    })
    r.call("user create not admin", "POST", u, toto, json={
        "email": "autre@example.com", "firstName": "Autre", "lastName": "Membre",
    })
    if created:
        r.call("user update", "PATCH", f"{u}/{created['id']}", admin, json={"city": "Lille"})
    r.call("user upgrade", "POST", f"{u}/{guest.id}/upgrade", admin)
    r.call("user upgrade not guest", "POST", f"{u}/{toto.id}/upgrade", admin)

    # Dashboards.
    r.call("dashboard member", "GET", f"{d}/member", toto)
    r.call("dashboard admin", "GET", f"{d}/admin", admin)
    r.call("dashboard admin refused", "GET", f"{d}/admin", toto)
    return r.steps


def test_route_table_is_unchanged():
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    assert _route_table() == reference["routes"]


def test_answers_are_unchanged(client, db, resend):
    steps = _scenario(client, db)
    if os.environ.get("EM088_WRITE") == "1":
        REFERENCE.write_text(
            json.dumps({"routes": _route_table(), "scenario": steps}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))["scenario"]
    assert [s["step"] for s in steps] == [s["step"] for s in reference]
    for got, expected in zip(steps, reference):
        assert got == expected, got["step"]
