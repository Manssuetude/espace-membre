"""EM-092 / EM-093 / EM-094: the reminder the day before a séance, the announcement of a new séance, and
the automatic reminder to give one's opinion after a séance. All go through the notification center, so
each member's choices are honoured and everything shows in the in-app history."""
import uuid
from datetime import date, datetime, time, timedelta

import pytest
from fastapi import BackgroundTasks

from app.models.notification import Notification
from app.models.session import Session as SessionModel, SessionRegistration
from app.schemas.session import CreateSessionRequest
from app.services import scheduler
from app.services.session_reminder_service import SessionReminderService
from app.services.session_service import SessionService
from tests.conftest import auth_headers, make_user

# 08:00 UTC on 10 December 2026 is 09:00 in Paris
NOW = datetime(2026, 12, 10, 8, 0)
TODAY, TOMORROW = date(2026, 12, 10), date(2026, 12, 11)


def make_session(db, day, status="upcoming", title=None, start=time(19, 0)):
    session = SessionModel(
        id=uuid.uuid4(), title=title or f"Séance du {day}", type="workshop", date=day, start_time=start,
        end_time=time(21, 0), max_participants=30, registered=0, status=status,
    )
    db.add(session)
    db.commit()
    return session


def register(db, session, user, attended=False):
    db.add(SessionRegistration(session_id=session.id, user_id=user.id, attended=attended))
    session.registered += 1
    db.commit()


def opt_out(client, user, type_key):
    client.put(f"/api/v1/notifications/preferences/{type_key}", json={"emailEnabled": False}, headers=auth_headers(user))


def mails_to(sent_emails, user):
    return [m for m in sent_emails if m["to_email"] == user.email]


def in_app(db, user, type_key):
    return db.query(Notification).filter_by(user_id=user.id, type=type_key).all()


# --- EM-092: the day before ---------------------------------------------------------------------------------------


def test_registered_people_are_reminded_the_day_before(db, sent_emails):
    session = make_session(db, TOMORROW, title="Atelier d'écriture")
    member = make_user(db)
    register(db, session, member)

    result = SessionReminderService(db).run(NOW)

    assert result == {"sessions": 1, "people": 1, "emails": 1}
    (mail,) = mails_to(sent_emails, member)
    assert "Atelier d'écriture" in mail["subject"]
    assert "19:00" in mail["html_content"]
    (row,) = in_app(db, member, "session_reminder_24h")
    assert "Atelier d'écriture" in row.title and row.link == f"/sessions/{session.id}"


def test_guests_invited_to_the_séance_are_reminded_too(db, sent_emails):
    session = make_session(db, TOMORROW)
    guest = make_user(db, role="guest")
    register(db, session, guest)

    SessionReminderService(db).run(NOW)

    assert len(mails_to(sent_emails, guest)) == 1


def test_people_who_are_not_registered_are_not_reminded(db, sent_emails):
    make_session(db, TOMORROW)
    outsider = make_user(db)

    SessionReminderService(db).run(NOW)

    assert mails_to(sent_emails, outsider) == [] and in_app(db, outsider, "session_reminder_24h") == []


def test_a_member_who_opted_out_still_gets_the_notification_in_the_app(client, db, sent_emails):
    session = make_session(db, TOMORROW)
    member = make_user(db)
    register(db, session, member)
    opt_out(client, member, "session_reminder_24h")

    result = SessionReminderService(db).run(NOW)

    assert mails_to(sent_emails, member) == []
    assert len(in_app(db, member, "session_reminder_24h")) == 1
    assert result == {"sessions": 1, "people": 1, "emails": 0}


def test_only_tomorrows_séances_are_covered(db, sent_emails):
    member = make_user(db)
    for day in (TODAY, TOMORROW + timedelta(days=1), TODAY - timedelta(days=1)):
        register(db, make_session(db, day), member)
    tomorrow = make_session(db, TOMORROW, title="Demain")
    register(db, tomorrow, member)

    result = SessionReminderService(db).run(NOW)

    assert result["sessions"] == 1
    assert "Demain" in mails_to(sent_emails, member)[0]["subject"]


def test_cancelled_séances_and_suspended_people_are_skipped(db, sent_emails):
    cancelled = make_session(db, TOMORROW, status="cancelled")
    register(db, cancelled, make_user(db))
    active = make_session(db, TOMORROW)
    suspended = make_user(db, status="suspended")
    register(db, active, suspended)

    assert SessionReminderService(db).run(NOW) == {"sessions": 1, "people": 0, "emails": 0}
    assert sent_emails == []


def test_a_séance_is_only_reminded_once(db, sent_emails):
    session = make_session(db, TOMORROW)
    register(db, session, make_user(db))
    service = SessionReminderService(db)

    service.run(NOW)
    second = service.run(NOW + timedelta(hours=3))

    assert second == {"sessions": 0, "people": 0, "emails": 0}
    assert len(sent_emails) == 1


def test_the_day_is_the_paris_day(db, sent_emails):
    session = make_session(db, TOMORROW)
    register(db, session, make_user(db))

    # 23:30 UTC on the 9th is already the 10th in Paris: the 11th is still "tomorrow"... of the 10th
    assert SessionReminderService(db).run(datetime(2026, 12, 9, 23, 30))["sessions"] == 1


def test_the_reminder_is_a_registered_job(db, sent_emails):
    import app.main  # noqa: F401  (importing the app registers the jobs)

    session = make_session(db, TOMORROW)
    register(db, session, make_user(db))

    outcomes = scheduler.run_jobs(db, now=NOW, only="session_reminders")

    assert outcomes["session_reminders"].detail == {"sessions": 1, "people": 1, "emails": 1}


# --- EM-093: a new séance ---------------------------------------------------------------------------------------------


def create_body(**overrides):
    body = {"title": "Nouvelle séance", "type": "workshop", "date": "2027-02-01", "startTime": "19:00", "endTime": "21:00", "maxParticipants": 20}
    body.update(overrides)
    return body


def test_creating_a_séance_announces_it_to_every_member(client, db, sent_emails):
    admin = make_user(db, role="admin")
    member = make_user(db)
    guest = make_user(db, role="guest")

    response = client.post("/api/v1/sessions", json=create_body(), headers=auth_headers(admin))

    assert response.status_code == 200, response.text
    assert len(mails_to(sent_emails, member)) == 1 and "Nouvelle séance" in mails_to(sent_emails, member)[0]["subject"]
    assert len(mails_to(sent_emails, admin)) == 1
    assert mails_to(sent_emails, guest) == []
    (row,) = in_app(db, member, "session_new")
    assert row.link and "Nouvelle séance" in row.title


def test_the_announcement_honours_each_members_choice(client, db, sent_emails):
    admin = make_user(db, role="admin")
    keeps, leaves = make_user(db), make_user(db)
    opt_out(client, leaves, "session_new")

    client.post("/api/v1/sessions", json=create_body(), headers=auth_headers(admin))

    assert len(mails_to(sent_emails, keeps)) == 1 and mails_to(sent_emails, leaves) == []
    assert len(in_app(db, leaves, "session_new")) == 1


def test_the_announcement_waits_for_the_response(db, sent_emails):
    admin = make_user(db, role="admin")
    make_user(db)
    tasks = BackgroundTasks()

    SessionService(db).create_session(CreateSessionRequest(**create_body()), str(admin.id), background_tasks=tasks)

    assert sent_emails == []  # nothing left yet: the mails follow the response


def test_a_séance_without_a_date_yet_is_announced_too(client, db, sent_emails):
    admin = make_user(db, role="admin")
    member = make_user(db)

    client.post("/api/v1/sessions", json=create_body(date=None, startTime=None, endTime=None), headers=auth_headers(admin))

    assert "date à venir" in mails_to(sent_emails, member)[0]["html_content"].lower()


# --- EM-094: asking for an opinion --------------------------------------------------------------------------------------


def done_session(db, days_ago=1, status="completed"):
    return make_session(db, TODAY - timedelta(days=days_ago), status=status, title="Séance passée")


def test_attendees_who_did_not_rate_get_a_reminder_the_day_after(db, sent_emails):
    from app.services.feedback_reminder_service import FeedbackReminderService

    session = done_session(db)
    attendee, absent = make_user(db), make_user(db)
    register(db, session, attendee, attended=True)
    register(db, session, absent, attended=False)

    result = FeedbackReminderService(db).run(NOW)

    assert result == {"sessions": 1}
    assert len(mails_to(sent_emails, attendee)) == 1 and mails_to(sent_emails, absent) == []
    assert len(in_app(db, attendee, "session_feedback_reminder")) == 1
    db.refresh(session)
    assert session.rating_reminder_sent is True


def test_the_feedback_reminder_is_sent_once(db, sent_emails):
    from app.services.feedback_reminder_service import FeedbackReminderService

    session = done_session(db)
    register(db, session, make_user(db), attended=True)
    service = FeedbackReminderService(db)

    service.run(NOW)

    assert service.run(NOW + timedelta(hours=3)) == {"sessions": 0}
    assert len(sent_emails) == 1


def test_a_member_who_opted_out_still_sees_it_in_the_app(client, db, sent_emails):
    from app.services.feedback_reminder_service import FeedbackReminderService

    session = done_session(db)
    member = make_user(db)
    register(db, session, member, attended=True)
    opt_out(client, member, "session_feedback_reminder")

    FeedbackReminderService(db).run(NOW)

    assert mails_to(sent_emails, member) == []
    assert len(in_app(db, member, "session_feedback_reminder")) == 1


def test_old_upcoming_and_cancelled_séances_are_ignored(db, sent_emails):
    from app.services.feedback_reminder_service import FeedbackReminderService

    for session in (done_session(db, days_ago=30), done_session(db, status="upcoming"), done_session(db, status="cancelled")):
        register(db, session, make_user(db), attended=True)

    assert FeedbackReminderService(db).run(NOW) == {"sessions": 0}
    assert sent_emails == []


def test_a_séance_of_today_is_not_asked_about_yet(db, sent_emails):
    from app.services.feedback_reminder_service import FeedbackReminderService

    register(db, done_session(db, days_ago=0), make_user(db), attended=True)

    assert FeedbackReminderService(db).run(NOW) == {"sessions": 0}


def test_those_who_already_rated_are_not_reminded(db, sent_emails):
    from app.services.feedback_reminder_service import FeedbackReminderService

    session = done_session(db)
    member = make_user(db)
    register(db, session, member, attended=True)
    db.query(SessionRegistration).update({"rating": 5})
    db.commit()

    FeedbackReminderService(db).run(NOW)

    assert mails_to(sent_emails, member) == []


def test_the_feedback_reminder_is_a_registered_job(db, sent_emails):
    import app.main  # noqa: F401

    session = done_session(db)
    register(db, session, make_user(db), attended=True)

    outcomes = scheduler.run_jobs(db, now=NOW, only="feedback_reminders")

    assert outcomes["feedback_reminders"].detail == {"sessions": 1}


def test_the_manual_reminder_endpoint_still_works_and_honours_the_choices(client, db, sent_emails):
    admin = make_user(db, role="admin")
    session = done_session(db)
    keeps, leaves = make_user(db), make_user(db)
    register(db, session, keeps, attended=True)
    register(db, session, leaves, attended=True)
    opt_out(client, leaves, "session_feedback_reminder")

    response = client.post(f"/api/v1/sessions/{session.id}/remind-ratings", headers=auth_headers(admin))

    assert response.status_code == 200, response.text
    assert len(mails_to(sent_emails, keeps)) == 1 and mails_to(sent_emails, leaves) == []
