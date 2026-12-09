"""EM-009: bulk emails leave the request path. The response must not wait for one mail
per member, and one failing recipient must not stop the others."""
import asyncio
import uuid
from datetime import date, datetime, timedelta

import pytest
from fastapi import BackgroundTasks

from app.models.questionnaire import Questionnaire
from app.models.theme import ThemeProposalWindow
from app.schemas.poll import CreatePollRequest
from app.services.bulk_email import Recipient, active_member_recipients, dispatch_bulk
from app.services.email_service import ResendEmailService
from app.services.poll_service import PollService
from tests.conftest import auth_headers, make_user


def run(background_tasks: BackgroundTasks) -> None:
    asyncio.run(background_tasks())


# --- the helper ---------------------------------------------------------------------------


def test_dispatch_defers_sending_until_background_tasks_run():
    sent = []
    tasks = BackgroundTasks()

    dispatch_bulk(tasks, lambda **kw: sent.append(kw["to_email"]) or True, [Recipient("a@x.fr", "A")])

    assert sent == []
    run(tasks)
    assert sent == ["a@x.fr"]


def test_dispatch_without_background_tasks_sends_inline():
    sent = []

    dispatch_bulk(None, lambda **kw: sent.append(kw["to_email"]) or True, [Recipient("a@x.fr", "A")])

    assert sent == ["a@x.fr"]


def test_common_arguments_reach_every_send():
    seen = []
    recipients = [Recipient("a@x.fr", "A"), Recipient("b@x.fr", "B")]

    dispatch_bulk(None, lambda **kw: seen.append(kw) or True, recipients, poll_title="Titre")

    assert seen == [
        {"to_email": "a@x.fr", "to_name": "A", "poll_title": "Titre"},
        {"to_email": "b@x.fr", "to_name": "B", "poll_title": "Titre"},
    ]


def test_one_failing_recipient_does_not_stop_the_rest():
    sent = []

    def flaky(**kw):
        if kw["to_email"] == "bad@x.fr":
            raise RuntimeError("provider down")
        sent.append(kw["to_email"])
        return True

    dispatch_bulk(None, flaky, [Recipient("a@x.fr", "A"), Recipient("bad@x.fr", "Bad"), Recipient("c@x.fr", "C")])

    assert sent == ["a@x.fr", "c@x.fr"]


def test_a_send_returning_false_is_counted_not_raised():
    from app.services.bulk_email import deliver_each

    result = deliver_each(lambda **kw: kw["to_email"] != "no@x.fr", [Recipient("a@x.fr", "A"), Recipient("no@x.fr", "N")])

    assert (result.sent, result.failed) == (1, 1)


def test_recipients_are_active_non_guest_members_only(db):
    member = make_user(db)
    admin = make_user(db, role="admin")
    make_user(db, role="guest")
    make_user(db, status="suspended")

    emails = {r.email for r in active_member_recipients(db)}

    assert emails == {member.email, admin.email}


# --- polls --------------------------------------------------------------------------------


@pytest.fixture
def poll_mails(monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(
        ResendEmailService,
        "send_poll_created_email",
        lambda self, **kw: sent.append(kw["to_email"]) or True,
    )
    return sent


def poll_request() -> CreatePollRequest:
    return CreatePollRequest(
        title="Sondage",
        startDate=date.today(),
        questions=[{"question": "Q ?", "options": [{"label": "A"}, {"label": "B"}]}],
    )


def test_create_poll_sends_nothing_inside_the_request(db, poll_mails):
    make_user(db)
    tasks = BackgroundTasks()

    PollService(db).create_poll(poll_request(), background_tasks=tasks)

    assert poll_mails == []
    run(tasks)
    assert len(poll_mails) == 1


def test_create_poll_endpoint_mails_every_active_member_and_nobody_else(client, db, poll_mails):
    admin = make_user(db, role="admin")
    member = make_user(db)
    make_user(db, role="guest")
    make_user(db, status="suspended")

    response = client.post(
        "/api/v1/polls",
        json={
            "title": "Sondage",
            "startDate": date.today().isoformat(),
            "questions": [{"question": "Q ?", "options": [{"label": "A"}, {"label": "B"}]}],
        },
        headers=auth_headers(admin),
    )

    assert response.status_code == 200
    assert sorted(poll_mails) == sorted([admin.email, member.email])


# --- theme window --------------------------------------------------------------------------


def test_closing_a_window_mails_members_in_the_background(client, db, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(
        ResendEmailService,
        "send_theme_window_closed_email",
        lambda self, **kw: sent.append(kw["to_email"]) or True,
    )
    admin = make_user(db, role="admin")
    member = make_user(db)
    window = ThemeProposalWindow(
        id=uuid.uuid4(),
        start_date=datetime.utcnow() - timedelta(days=1),
        end_date=datetime.utcnow() + timedelta(days=5),
        is_active=True,
        created_by=admin.id,
    )
    db.add(window)
    db.commit()

    response = client.post(f"/api/v1/themes/window/{window.id}/close", headers=auth_headers(admin))

    assert response.status_code == 200
    assert sorted(sent) == sorted([admin.email, member.email])


# --- questionnaires ------------------------------------------------------------------------


def test_publishing_a_questionnaire_mails_members_in_the_background(client, db, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(
        ResendEmailService,
        "send_questionnaire_published_email",
        lambda self, **kw: sent.append(kw["to_email"]) or True,
    )
    admin = make_user(db, role="admin")
    member = make_user(db)
    questionnaire = Questionnaire(id=uuid.uuid4(), title="Enquête", status="draft")
    db.add(questionnaire)
    db.commit()

    response = client.patch(
        f"/api/v1/questionnaires/{questionnaire.id}",
        json={"status": "published"},
        headers=auth_headers(admin),
    )

    assert response.status_code == 200
    assert sorted(sent) == sorted([admin.email, member.email])


# --- nothing is sent while the request is still running ---------------------------------------


def test_closing_a_window_defers_its_mails(db, monkeypatch):
    from app.services.theme_service import ThemeService

    sent: list[str] = []
    monkeypatch.setattr(
        ResendEmailService,
        "send_theme_window_closed_email",
        lambda self, **kw: sent.append(kw["to_email"]) or True,
    )
    make_user(db)
    window = ThemeProposalWindow(
        id=uuid.uuid4(),
        start_date=datetime.utcnow() - timedelta(days=1),
        end_date=datetime.utcnow() + timedelta(days=5),
        is_active=True,
    )
    db.add(window)
    db.commit()
    tasks = BackgroundTasks()

    assert ThemeService(db).close_window(str(window.id), tasks) is True

    assert sent == []
    run(tasks)
    assert len(sent) == 1


def test_opening_a_window_defers_its_mails(db, monkeypatch):
    from app.schemas.theme import OpenWindowRequest
    from app.services.theme_service import ThemeService

    sent: list[str] = []
    monkeypatch.setattr(
        ResendEmailService,
        "send_theme_window_opened_email",
        lambda self, **kw: sent.append(kw["to_email"]) or True,
    )
    admin = make_user(db, role="admin")
    tasks = BackgroundTasks()

    ThemeService(db).open_window(OpenWindowRequest(duration=7), str(admin.id), tasks)

    assert sent == []
    run(tasks)
    assert len(sent) == 1


def test_publishing_a_questionnaire_defers_its_mails(db, monkeypatch):
    from app.schemas.questionnaire import UpdateQuestionnaireRequest
    from app.services.questionnaire_service import QuestionnaireService

    sent: list[str] = []
    monkeypatch.setattr(
        ResendEmailService,
        "send_questionnaire_published_email",
        lambda self, **kw: sent.append(kw["to_email"]) or True,
    )
    make_user(db)
    questionnaire = Questionnaire(id=uuid.uuid4(), title="Enquête", status="draft")
    db.add(questionnaire)
    db.commit()
    tasks = BackgroundTasks()

    QuestionnaireService(db).update_questionnaire(
        str(questionnaire.id), UpdateQuestionnaireRequest(status="published"), tasks
    )

    assert sent == []
    run(tasks)
    assert len(sent) == 1
