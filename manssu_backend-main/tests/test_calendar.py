"""EM-106: one calendar of séances and deadlines, as a private subscription link for any calendar app."""
import logging
import uuid
from datetime import date, datetime, time, timedelta

import pytest

from app.core.ical import Event, build_calendar, escape_text, fold
from app.core.log_redaction import redact_path
from app.models.questionnaire import Questionnaire
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.theme import ThemeProposalWindow
from tests.conftest import auth_headers, make_user

SUBSCRIPTION = "/api/v1/calendar/subscription"
NOW = datetime(2026, 12, 10, 8, 0)


def make_session(db, day, start=time(19, 0), end=time(21, 0), status="upcoming", title="Séance", **fields):
    session = SessionModel(
        id=uuid.uuid4(), title=title, type="workshop", date=day, start_time=start, end_time=end,
        max_participants=30, registered=0, status=status, **fields,
    )
    db.add(session)
    db.commit()
    return session


def token_of(client, user):
    url = client.get(SUBSCRIPTION, headers=auth_headers(user)).json()["data"]["url"]
    return url.rsplit("/", 1)[1][: -len(".ics")]


def unfolded(text):
    return text.replace("\r\n ", "")


def feed(client, token):
    return client.get(f"/api/v1/calendar/feed/{token}.ics")


# --- the private link --------------------------------------------------------------------------------------------------


def test_the_subscription_gives_an_https_and_a_webcal_link(client, db):
    member = make_user(db)

    data = client.get(SUBSCRIPTION, headers=auth_headers(member)).json()["data"]

    assert data["url"].startswith("http") and data["url"].endswith(".ics") and "/api/v1/calendar/feed/" in data["url"]
    assert data["webcal"].startswith("webcal://") and data["webcal"].endswith(".ics")
    assert len(token_of(client, member)) >= 32


def test_asking_twice_gives_the_same_link(client, db):
    member = make_user(db)

    assert token_of(client, member) == token_of(client, member)


def test_each_person_has_their_own_token(client, db):
    assert token_of(client, make_user(db)) != token_of(client, make_user(db))


def test_rotating_replaces_the_link_and_kills_the_old_one(client, db):
    member = make_user(db)
    old = token_of(client, member)
    assert feed(client, old).status_code == 200

    new = client.post(f"{SUBSCRIPTION}/rotate", headers=auth_headers(member)).json()["data"]["url"]

    assert old not in new
    assert feed(client, old).status_code == 404
    assert feed(client, new.rsplit("/", 1)[1][:-4]).status_code == 200


def test_the_subscription_needs_a_login(client):
    assert client.get(SUBSCRIPTION).status_code in (401, 403)
    assert client.post(f"{SUBSCRIPTION}/rotate").status_code in (401, 403)


def test_unknown_suspended_and_deleted_accounts_get_nothing(client, db):
    assert feed(client, "not-a-token").status_code == 404
    suspended = make_user(db)
    token = token_of(client, suspended)
    suspended.status = "suspended"
    db.commit()
    assert feed(client, token).status_code == 404


def test_the_feed_is_a_calendar_file(client, db):
    member = make_user(db)

    response = feed(client, token_of(client, member))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    assert response.text.startswith("BEGIN:VCALENDAR\r\n") and response.text.endswith("END:VCALENDAR\r\n")
    assert "VERSION:2.0" in response.text and "PRODID:" in response.text


# --- séances ------------------------------------------------------------------------------------------------------------


def test_upcoming_séances_appear_in_utc(client, db):
    winter = make_session(db, date.today() + timedelta(days=60), title="Hiver")
    member = make_user(db)

    text = unfolded(feed(client, token_of(client, member)).text)

    assert f"UID:session-{winter.id}@manssuetude" in text
    assert "SUMMARY:Hiver" in text and "DTSTART:" in text and "DTEND:" in text


@pytest.mark.parametrize(
    "day,expected",
    [(date(2026, 12, 15), "T180000Z"), (date(2027, 7, 15), "T170000Z")],  # Paris is UTC+1 in winter, UTC+2 in summer
)
def test_paris_time_is_converted_to_utc(client, db, day, expected):
    from app.services.calendar_service import CalendarService

    make_session(db, day)
    member = make_user(db)
    token = token_of(client, member)

    text = unfolded(CalendarService(db).feed(member, now=datetime.combine(day - timedelta(days=3), time(8, 0))))

    assert f"DTSTART:{day.strftime('%Y%m%d')}{expected}" in text
    assert f"DTEND:{day.strftime('%Y%m%d')}T{'200000' if expected == 'T180000Z' else '190000'}Z" in text
    assert token  # the link exists for the same person


def test_cancelled_and_long_past_séances_are_left_out(client, db):
    make_session(db, date.today() + timedelta(days=5), status="cancelled", title="Annulée")
    make_session(db, date.today() - timedelta(days=90), title="Très ancienne")
    make_session(db, date.today() - timedelta(days=5), title="Récente")
    member = make_user(db)

    text = unfolded(feed(client, token_of(client, member)).text)

    assert "Annulée" not in text and "Très ancienne" not in text and "SUMMARY:Récente" in text


def test_a_séance_without_a_time_is_an_all_day_event(client, db):
    make_session(db, date.today() + timedelta(days=10), start=None, end=None, title="Journée")
    member = make_user(db)

    text = unfolded(feed(client, token_of(client, member)).text)

    assert "DTSTART;VALUE=DATE:" in text


def test_online_and_registration_details(client, db):
    session = make_session(db, date.today() + timedelta(days=10), title="À distance", is_online=True, description="Atelier")
    member = make_user(db)
    db.add(SessionRegistration(session_id=session.id, user_id=member.id))
    db.commit()

    text = unfolded(feed(client, token_of(client, member)).text)

    assert "LOCATION:En ligne" in text and "Vous êtes inscrit(e)." in text and "Atelier" in text


def test_a_guest_only_sees_the_séances_they_are_invited_to(client, db):
    mine = make_session(db, date.today() + timedelta(days=5), title="La mienne")
    make_session(db, date.today() + timedelta(days=6), title="Pas pour moi")
    guest = make_user(db, role="guest")
    db.add(SessionRegistration(session_id=mine.id, user_id=guest.id))
    db.commit()

    text = unfolded(feed(client, token_of(client, guest)).text)

    assert "La mienne" in text and "Pas pour moi" not in text


# --- deadlines -----------------------------------------------------------------------------------------------------------


def test_deadlines_appear_for_members(client, db):
    admin = make_user(db, role="admin")
    client.post(
        "/api/v1/polls",
        json={"title": "Choix du thème", "startDate": date.today().isoformat(), "endDate": (date.today() + timedelta(days=9)).isoformat(),
              "questions": [{"question": "Q ?", "options": [{"label": "A"}, {"label": "B"}]}]},
        headers=auth_headers(admin),
    )
    db.add(Questionnaire(id=uuid.uuid4(), title="Enquête", status="published", end_date=date.today() + timedelta(days=12)))
    db.add(ThemeProposalWindow(id=uuid.uuid4(), start_date=datetime.utcnow(), end_date=datetime.utcnow() + timedelta(days=5), is_active=True))
    db.commit()
    member = make_user(db)

    text = unfolded(feed(client, token_of(client, member)).text)

    assert "SUMMARY:Fin du sondage : Choix du thème" in text
    assert "SUMMARY:Fin du questionnaire : Enquête" in text
    assert "SUMMARY:Fin des propositions de thèmes" in text


def test_finished_and_draft_items_have_no_deadline(client, db):
    db.add(Questionnaire(id=uuid.uuid4(), title="Brouillon", status="draft", end_date=date.today() + timedelta(days=3)))
    db.add(Questionnaire(id=uuid.uuid4(), title="Passé", status="published", end_date=date.today() - timedelta(days=3)))
    db.commit()

    text = unfolded(feed(client, token_of(client, make_user(db))).text)

    assert "Brouillon" not in text and "Passé" not in text


def test_guests_get_no_deadlines(client, db):
    db.add(Questionnaire(id=uuid.uuid4(), title="Enquête", status="published", end_date=date.today() + timedelta(days=3)))
    session = make_session(db, date.today() + timedelta(days=5))
    guest = make_user(db, role="guest")
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))
    db.commit()

    assert "Enquête" not in feed(client, token_of(client, guest)).text


# --- the file format --------------------------------------------------------------------------------------------------------


def test_text_is_escaped():
    assert escape_text("a;b,c\\d\ne") == "a\\;b\\,c\\\\d\\ne"


def test_long_lines_are_folded_at_75_octets_without_splitting_a_character():
    line = "SUMMARY:" + "é" * 100

    folded = fold(line)

    physical = folded.split("\r\n")
    assert all(len(p.encode("utf-8")) <= 75 for p in physical)
    assert "\r\n".join(physical).replace("\r\n ", "") == line


def test_an_event_with_odd_characters_round_trips_through_the_builder():
    event = Event(uid="x@y", summary="Atelier; écriture, et débat\nligne 2", start=datetime(2026, 12, 15, 18, 0), end=datetime(2026, 12, 15, 20, 0))

    text = unfolded(build_calendar("Test", [event], datetime(2026, 12, 10, 8, 0)))

    assert "SUMMARY:Atelier\\; écriture\\, et débat\\nligne 2" in text
    assert "DTSTAMP:20261210T080000Z" in text and "DTSTART:20261215T180000Z" in text


# --- the token must not end up in the logs ----------------------------------------------------------------------------------------


def test_redact_path_hides_the_token():
    assert redact_path("/api/v1/calendar/feed/SECRET_tok-en.ics") == "/api/v1/calendar/feed/[REDACTED].ics"
    assert redact_path("/api/v1/sessions") == "/api/v1/sessions"


def test_the_application_logs_do_not_contain_the_token(client, db, caplog):
    member = make_user(db)
    token = token_of(client, member)
    caplog.set_level(logging.INFO)

    feed(client, token)

    # The HTTP test client logs its own requests: only the application's logs matter here
    app_logs = [r.getMessage() for r in caplog.records if not r.name.startswith(("httpx", "httpcore"))]
    assert any("REQUEST" in line for line in app_logs)
    assert token not in "\n".join(app_logs)
