"""EM-063: before each séance the Communication Digitale team receives the list of members who
refuse photos or videos. EM-068: members get a birthday mail on the day. Both are scheduled jobs,
idempotent, run with an injected clock."""
import uuid
from datetime import date, datetime, time, timedelta

import pytest

from app.models.commission import Commission, CommissionMember
from app.models.session import Session as SessionModel, SessionRegistration
from app.services import scheduler
from app.services.birthday_service import BirthdayService
from app.services.media_consent_service import MediaConsentDigestService
from tests.conftest import make_user

# 08:00 UTC on 10 December 2026 is 09:00 in Paris: "today" is the 10th, "tomorrow" the 11th
NOW = datetime(2026, 12, 10, 8, 0)
TODAY = date(2026, 12, 10)
TOMORROW = date(2026, 12, 11)


# --- shared helpers ----------------------------------------------------------------------------------------


def make_session(db, day, status="upcoming", title=None):
    session = SessionModel(
        id=uuid.uuid4(), title=title or f"Séance du {day}", type="workshop", date=day, start_time=time(19, 0),
        end_time=time(21, 0), max_participants=30, registered=0, status=status,
    )
    db.add(session)
    db.commit()
    return session


def register(db, session, user):
    db.add(SessionRegistration(session_id=session.id, user_id=user.id))
    session.registered += 1
    db.commit()


def named(db, first, last, **fields):
    user = make_user(db)
    user.first_name, user.last_name = first, last
    for key, value in fields.items():
        setattr(user, key, value)
    db.commit()
    return user


def communication_team(db):
    leader, member = make_user(db), make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Communication Digitale", status="active", leader_id=leader.id)
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=member.id))
    db.commit()
    return leader, member


def to(sent_emails, user):
    return [m for m in sent_emails if m["to_email"] == user.email]


# --- EM-063: media consent digest ---------------------------------------------------------------------------


def test_the_team_gets_the_refusals_of_the_registered_members_the_day_before(db, sent_emails):
    leader, member = communication_team(db)
    session = make_session(db, TOMORROW, title="Atelier d'écriture")
    no_photo = named(db, "Alice", "Martin", photo_refused=True)
    no_video = named(db, "Bruno", "Durand", video_refused=True)
    neither = named(db, "Clara", "Petit", photo_refused=True, video_refused=True)
    fine = named(db, "David", "Roux")
    for person in (no_photo, no_video, neither, fine):
        register(db, session, person)

    result = MediaConsentDigestService(db).run(NOW)

    assert result == {"sessions": 1, "emails": 2}
    assert {m["to_email"] for m in sent_emails} == {leader.email, member.email}
    mail = sent_emails[0]
    assert "Atelier d'écriture" in mail["subject"]
    body = mail["html_content"]
    assert "Alice Martin" in body and "Bruno Durand" in body and "Clara Petit" in body
    assert "David Roux" not in body


def test_the_mail_says_which_refusal_each_person_made(db, sent_emails):
    communication_team(db)
    session = make_session(db, TOMORROW)
    register(db, session, named(db, "Alice", "Martin", photo_refused=True))
    register(db, session, named(db, "Bruno", "Durand", video_refused=True))
    register(db, session, named(db, "Clara", "Petit", photo_refused=True, video_refused=True))

    MediaConsentDigestService(db).run(NOW)

    body = sent_emails[0]["html_content"]
    assert "Alice Martin (photo)" in body
    assert "Bruno Durand (vidéo)" in body
    assert "Clara Petit (photo et vidéo)" in body


def test_when_nobody_refuses_the_team_is_told_so(db, sent_emails):
    communication_team(db)
    register(db, make_session(db, TOMORROW), named(db, "Alice", "Martin"))

    MediaConsentDigestService(db).run(NOW)

    assert "Aucune restriction" in sent_emails[0]["html_content"]


def test_a_séance_is_only_announced_once(db, sent_emails):
    communication_team(db)
    make_session(db, TOMORROW)
    service = MediaConsentDigestService(db)

    first, second = service.run(NOW), service.run(NOW + timedelta(hours=3))

    assert first["sessions"] == 1 and second == {"sessions": 0, "emails": 0}


def test_today_is_covered_but_not_further_than_tomorrow(db, sent_emails):
    communication_team(db)
    today = make_session(db, TODAY, title="Aujourd'hui")
    make_session(db, TODAY + timedelta(days=2), title="Dans deux jours")
    make_session(db, TODAY - timedelta(days=1), title="Hier")

    result = MediaConsentDigestService(db).run(NOW)

    assert result["sessions"] == 1
    assert "Aujourd'hui" in sent_emails[0]["subject"]
    assert today is not None


def test_cancelled_séances_are_skipped(db, sent_emails):
    communication_team(db)
    make_session(db, TOMORROW, status="cancelled")

    assert MediaConsentDigestService(db).run(NOW) == {"sessions": 0, "emails": 0}


def test_guests_and_members_who_are_not_registered_are_not_listed(db, sent_emails):
    communication_team(db)
    session = make_session(db, TOMORROW)
    guest = make_user(db, role="guest")
    guest.photo_refused = True
    stranger = named(db, "Zoé", "Absente", photo_refused=True)
    db.commit()
    register(db, session, guest)

    MediaConsentDigestService(db).run(NOW)

    body = sent_emails[0]["html_content"]
    assert "Aucune restriction" in body and "Zoé Absente" not in body


def test_names_cannot_inject_html_into_the_digest(db, sent_emails):
    communication_team(db)
    session = make_session(db, TOMORROW)
    register(db, session, named(db, "<script>alert(1)</script>", "X", photo_refused=True))

    MediaConsentDigestService(db).run(NOW)

    body = sent_emails[0]["html_content"]
    assert "<script>" not in body and "&lt;script&gt;" in body


def test_without_a_communication_team_nothing_is_sent_and_the_séance_is_not_marked(db, sent_emails):
    make_session(db, TOMORROW)
    service = MediaConsentDigestService(db)

    assert service.run(NOW) == {"sessions": 0, "emails": 0}

    communication_team(db)
    assert service.run(NOW) == {"sessions": 1, "emails": 2}


def test_the_media_digest_is_a_registered_job(db, sent_emails):
    import app.main  # noqa: F401  (importing the app registers the jobs)

    communication_team(db)
    make_session(db, TOMORROW)

    outcomes = scheduler.run_jobs(db, now=NOW, only="media_consent_digest")

    assert outcomes["media_consent_digest"].ok is True
    assert outcomes["media_consent_digest"].detail == {"sessions": 1, "emails": 2}


# --- EM-068: birthdays -----------------------------------------------------------------------------------------------


def test_a_member_is_wished_a_happy_birthday_on_the_day(db, sent_emails):
    member = named(db, "Léa", "Martin", date_of_birth=date(1990, 12, 10))

    result = BirthdayService(db).run(NOW)

    assert result == {"sent": 1}
    (mail,) = to(sent_emails, member)
    assert "Joyeux anniversaire" in mail["subject"] and "Léa" in mail["subject"]


def test_nobody_else_is_mailed(db, sent_emails):
    named(db, "Other", "Day", date_of_birth=date(1990, 12, 11))
    named(db, "No", "Date")
    guest = make_user(db, role="guest")
    guest.date_of_birth = date(1990, 12, 10)
    suspended = make_user(db, status="suspended")
    suspended.date_of_birth = date(1990, 12, 10)
    db.commit()

    assert BirthdayService(db).run(NOW) == {"sent": 0}
    assert sent_emails == []


def test_a_birthday_is_mailed_once_a_year_even_if_the_job_runs_twice(db, sent_emails):
    named(db, "Léa", "Martin", date_of_birth=date(1990, 12, 10))
    service = BirthdayService(db)

    service.run(NOW)
    service.run(NOW + timedelta(hours=4))

    assert len(sent_emails) == 1
    next_year = datetime(2027, 12, 10, 8, 0)
    service.run(next_year)
    assert len(sent_emails) == 2


def test_the_age_is_never_in_the_mail(db, sent_emails):
    named(db, "Léa", "Martin", date_of_birth=date(1990, 12, 10))

    BirthdayService(db).run(NOW)

    mail = sent_emails[0]
    assert "36" not in mail["subject"] and "1990" not in mail["subject"] + mail["html_content"]


def test_a_leap_day_birthday_is_celebrated_on_the_28th_in_common_years(db, sent_emails):
    named(db, "Bis", "Sextile", date_of_birth=date(1992, 2, 29))
    service = BirthdayService(db)

    assert service.run(datetime(2027, 2, 27, 8, 0)) == {"sent": 0}
    assert service.run(datetime(2027, 2, 28, 8, 0)) == {"sent": 1}


def test_a_leap_day_birthday_is_celebrated_on_the_29th_in_leap_years(db, sent_emails):
    named(db, "Bis", "Sextile", date_of_birth=date(1992, 2, 29))
    service = BirthdayService(db)

    assert service.run(datetime(2028, 2, 28, 8, 0)) == {"sent": 0}
    assert service.run(datetime(2028, 2, 29, 8, 0)) == {"sent": 1}


def test_the_day_is_the_paris_day_not_the_utc_day(db, sent_emails):
    named(db, "Léa", "Martin", date_of_birth=date(1990, 12, 11))

    # 23:30 UTC on the 10th is already the 11th in Paris
    assert BirthdayService(db).run(datetime(2026, 12, 10, 23, 30)) == {"sent": 1}


def test_the_birthday_job_is_registered(db, sent_emails):
    import app.main  # noqa: F401

    named(db, "Léa", "Martin", date_of_birth=date(1990, 12, 10))

    outcomes = scheduler.run_jobs(db, now=NOW, only="birthday_mails")

    assert outcomes["birthday_mails"].detail == {"sent": 1}
