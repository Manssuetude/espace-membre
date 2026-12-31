"""EM-089: the member side of the questionnaires and of the resources answers exactly as
before its split.

tests/fixtures/em089_reference.json was written from the code before EM-089: the route table
of these domains, and a scenario that calls every member route with the HTTP status and JSON
of each answer. Ids become stable tokens (<id1>, <id2>... in order of appearance), dates and
times become markers. The dashboard, the mails and the library have their own references
(EM-088, EM-086, EM-087). Regenerate only for an intended change:
EM089_WRITE=1 pytest tests/test_em089_reference.py
"""
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from app.core.cache import list_cache
from app.main import app
from app.models.commission import Commission, CommissionMember
from app.models.questionnaire import Questionnaire, QuestionnaireOption, QuestionnaireQuestion
from app.models.resource import Resource
from app.models.session import Session as SessionModel, SessionRegistration
from tests.conftest import auth_headers, grant_capability, make_user

REFERENCE = Path(__file__).parent / "fixtures" / "em089_reference.json"
PREFIXES = ("/api/v1/questionnaires", "/api/v1/resources")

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

    def call(self, label, method, path, user, sort_answers=False, **kwargs):
        response = self.client.request(method, path, headers=auth_headers(user), **kwargs)
        try:
            body = response.json()
        except ValueError:
            body = response.text
        normalized = self._normalize(body)
        if sort_answers:
            # The answers of a response have no ORDER BY: compare them sorted by question
            # (whose tokens were given by an earlier step).
            for item in normalized["data"]["data"]:
                item["answers"].sort(key=lambda answer: answer["questionId"])
        self.steps.append({"step": label, "status": response.status_code, "body": normalized})
        return body.get("data") if isinstance(body, dict) else None


def _route_table():
    return [
        {"path": r.path, "methods": sorted(r.methods), "name": r.name}
        for r in app.routes
        if getattr(r, "path", "").startswith(PREFIXES)
    ]


def _person(db, first, role="member"):
    user = make_user(db, role=role, email=f"{first.lower()}@example.com")
    user.first_name, user.last_name = first, "Test"
    db.commit()
    return user


def _questionnaire(db, title, kinds, **fields):
    fields = {"status": "published", **fields}
    questionnaire = Questionnaire(id=uuid.uuid4(), title=title, description="Description", **fields)
    db.add(questionnaire)
    db.flush()
    questions = []
    for index, (kind, required) in enumerate(kinds):
        question = QuestionnaireQuestion(id=uuid.uuid4(), questionnaire_id=questionnaire.id, question=f"Question {index}",
                                         type=kind, required=required, order_index=index)
        db.add(question)
        db.flush()
        options = []
        if kind in ("single_choice", "multiple_choice"):
            options = [QuestionnaireOption(id=uuid.uuid4(), question_id=question.id, label=label, order_index=i)
                       for i, label in enumerate(("Oui", "Non", "Peut-être"))]
            db.add_all(options)
        questions.append((question, options))
    db.commit()
    return questionnaire, questions


def _questionnaires(client, db, r, toto, titi, guest):
    kinds = [("single_choice", True), ("multiple_choice", False), ("text", False), ("rating", False),
             ("number", False), ("date", False)]
    main, questions = _questionnaire(db, "Bilan de l'année", kinds)
    _questionnaire(db, "Nominatif", [("text", True)], is_anonymous=False)
    _questionnaire(db, "Brouillon", [("text", False)], status="draft")
    _questionnaire(db, "Fini", [("text", False)], end_date=date.today() - timedelta(days=1))
    _questionnaire(db, "Plus tard", [("text", False)], start_date=date.today() + timedelta(days=3))
    q = "/api/v1/questionnaires"
    (single, s_opts), (multiple, m_opts), (text_, _), (rating, _), (number, _), (day, _) = questions
    answers = [
        {"questionId": str(single.id), "type": "single_choice", "answer": {"optionId": str(s_opts[0].id)}},
        {"questionId": str(multiple.id), "type": "multiple_choice",
         "answer": {"optionIds": [str(m_opts[0].id), str(m_opts[2].id)]}},
        {"questionId": str(text_.id), "type": "text", "answer": {"text": "Très bien"}},
        {"questionId": str(rating.id), "type": "rating", "answer": {"rating": 4}},
        {"questionId": str(number.id), "type": "number", "answer": {"number": 12.5}},
        {"questionId": str(day.id), "type": "date", "answer": {"date": "2026-03-01"}},
    ]
    r.call("unanswered", "GET", f"{q}/me/unanswered", toto)
    r.call("history empty", "GET", f"{q}/me/history", toto)
    r.call("detail", "GET", f"{q}/{main.id}/me", toto)
    r.call("detail missing", "GET", f"{q}/{uuid.uuid4()}/me", toto)
    r.call("draft answers", "POST", f"{q}/{main.id}/me/answers", toto, json={"answers": answers[2:3], "submit": False})
    r.call("detail draft", "GET", f"{q}/{main.id}/me", toto)
    r.call("missing required", "POST", f"{q}/{main.id}/me/answers", titi, json={"answers": answers[1:2], "submit": True})
    r.call("wrong option", "POST", f"{q}/{main.id}/me/answers", titi, json={"answers": [
        {"questionId": str(single.id), "type": "single_choice", "answer": {"optionId": str(m_opts[0].id)}}
    ], "submit": True})
    r.call("wrong type", "POST", f"{q}/{main.id}/me/answers", titi, json={"answers": [
        {"questionId": str(single.id), "type": "text", "answer": {"text": "x"}}
    ], "submit": True})
    r.call("submit", "POST", f"{q}/{main.id}/me/answers", toto, json={"answers": answers, "submit": True})
    r.call("edit within window", "POST", f"{q}/{main.id}/me/answers", toto, json={"answers": [
        answers[0] | {"answer": {"optionId": str(s_opts[1].id)}}, *answers[1:]
    ], "submit": True})
    r.call("detail submitted", "GET", f"{q}/{main.id}/me", toto)
    r.call("unanswered after", "GET", f"{q}/me/unanswered", toto)
    r.call("history", "GET", f"{q}/me/history", toto, sort_answers=True)
    r.call("unanswered page", "GET", f"{q}/me/unanswered", titi, params={"page": 1, "limit": 1})
    r.call("unanswered guest", "GET", f"{q}/me/unanswered", guest)


def _resources(client, db, r, toto, titi, guest, publisher):
    today = date.today()
    sessions = []
    for title, theme, days, status in (("Ancienne", "La liberté", -20, "upcoming"), ("Récente", "Le temps", -3, "upcoming"),
                                       ("Annulée", "Le temps", -10, "cancelled"), ("Prochaine", "La liberté", 4, "upcoming")):
        session = SessionModel(id=uuid.uuid4(), title=title, type="workshop", theme=theme,
                               date=today + timedelta(days=days), max_participants=20, status=status)
        db.add(session)
        sessions.append(session)
    db.flush()
    old, recent, cancelled, next_ = sessions
    db.add(SessionRegistration(session_id=recent.id, user_id=toto.id))
    for index, (title, session, kind, status, rtype) in enumerate((
        ("Texte", old, "session_resource", "approved", "file"),
        ("Vidéo", old, "session_resource", "approved", "video"),
        ("Compte rendu", recent, "minutes", "approved", "file"),
        ("En attente", recent, "session_resource", "pending", "audio"),
        ("Hors séance", None, "session_resource", "approved", "folder"),
        ("Pour bientôt", next_, "session_resource", "approved", "file"),
    )):
        db.add(Resource(id=uuid.uuid4(), title=title, description=f"Description {index}", type=rtype,
                        link=f"https://exemple.test/{index}", session_id=session.id if session else None, kind=kind,
                        status=status, created_by=publisher.id, category="Lecture",
                        created_at=datetime(2026, 1, 1 + index, 10, 0)))
    db.commit()
    res = "/api/v1/resources"
    r.call("resources", "GET", res, toto)
    r.call("resources session", "GET", res, toto, params={"sessionId": str(old.id)})
    r.call("resources theme", "GET", res, toto, params={"theme": "Le temps"})
    r.call("resources minutes", "GET", res, toto, params={"kind": "minutes"})
    r.call("resources type", "GET", res, toto, params={"type": "video"})
    r.call("resources search", "GET", res, toto, params={"search": "compte"})
    r.call("resources page", "GET", res, toto, params={"page": 2, "limit": 2})
    r.call("resources guest", "GET", res, guest)
    r.call("history", "GET", f"{res}/sessions/history", toto)
    r.call("history all", "GET", f"{res}/sessions/history", toto, params={"onlyPastSessions": "false"})
    r.call("history theme", "GET", f"{res}/sessions/history", toto, params={"theme": "La liberté"})
    r.call("history dates", "GET", f"{res}/sessions/history", toto, params={
        "startDate": (today - timedelta(days=12)).isoformat(), "endDate": today.isoformat()})
    r.call("history cancelled", "GET", f"{res}/sessions/history", toto, params={"sessionStatus": "cancelled"})
    r.call("history page", "GET", f"{res}/sessions/history", toto, params={"page": 2, "limit": 1})
    r.call("themes", "GET", f"{res}/themes", toto)
    r.call("permissions member", "GET", f"{res}/permissions", toto)
    r.call("permissions publisher", "GET", f"{res}/permissions", publisher)


def _scenario(client, db):
    toto, titi = _person(db, "Toto"), _person(db, "Titi")
    guest = _person(db, "Gus", role="guest")
    publisher = _person(db, "Pub")
    commission = Commission(id=uuid.uuid4(), name="Ressources", status="active",
                            created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=publisher.id))
    db.commit()
    grant_capability(commission.id, "publish_session_resources", granted_by=publisher.id)
    r = Recorder(client)
    _questionnaires(client, db, r, toto, titi, guest)
    _resources(client, db, r, toto, titi, guest, publisher)
    return r.steps


def test_route_table_is_unchanged():
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    assert _route_table() == reference["routes"]


def test_answers_are_unchanged(client, db, resend):
    steps = _scenario(client, db)
    if os.environ.get("EM089_WRITE") == "1":
        REFERENCE.write_text(
            json.dumps({"routes": _route_table(), "scenario": steps}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))["scenario"]
    assert [s["step"] for s in steps] == [s["step"] for s in reference]
    for got, expected in zip(steps, reference):
        assert got == expected, got["step"]
