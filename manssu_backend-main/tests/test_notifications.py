"""EM-090: notification center. In-app history (read / unread), a preference per member and per type of
mail, honoured by every announcement sent to members."""
import uuid
from datetime import date, datetime, timedelta

import pytest

from app.core.notification_types import NOTIFICATION_TYPES
from app.models.notification import Notification, NotificationPreference
from app.services.bulk_email import active_member_recipients
from app.services.notification_service import NotificationService, announce_to_members
from tests.conftest import auth_headers, make_user

URL = "/api/v1/notifications"


def note(db, user, title="Titre", type="poll_created", read=False, age_days=0):
    row = Notification(
        id=uuid.uuid4(), user_id=user.id, type=type, title=title, body="Corps",
        created_at=datetime.utcnow() - timedelta(days=age_days), read_at=datetime.utcnow() if read else None,
    )
    db.add(row)
    db.commit()
    return row


def opt_out(client, user, type_key):
    return client.put(f"{URL}/preferences/{type_key}", json={"emailEnabled": False}, headers=auth_headers(user))


# --- history --------------------------------------------------------------------------------------------------------


def test_the_history_is_newest_first_with_the_unread_count(client, db):
    member = make_user(db)
    note(db, member, "Ancienne", age_days=5)
    note(db, member, "Récente", age_days=0)
    note(db, member, "Lue", age_days=2, read=True)

    data = client.get(URL, headers=auth_headers(member)).json()["data"]

    assert [n["title"] for n in data["data"]] == ["Récente", "Lue", "Ancienne"]
    assert data["unreadCount"] == 2 and data["total"] == 3
    first = data["data"][0]
    assert {"id", "type", "title", "body", "createdAt", "read", "link"} <= first.keys()


def test_only_unread_can_be_requested_and_pages_are_bounded(client, db):
    member = make_user(db)
    for i in range(5):
        note(db, member, f"N{i}", age_days=i)
    note(db, member, "Déjà lue", read=True)

    unread = client.get(f"{URL}?unread=true", headers=auth_headers(member)).json()["data"]
    page = client.get(f"{URL}?limit=2&page=2", headers=auth_headers(member)).json()["data"]

    assert unread["total"] == 5 and all(not n["read"] for n in unread["data"])
    assert len(page["data"]) == 2 and page["totalPages"] == 3


def test_a_member_only_sees_their_own_notifications(client, db):
    mine, other = make_user(db), make_user(db)
    note(db, other, "Secret de l'autre")

    text = client.get(URL, headers=auth_headers(mine)).text

    assert "Secret de l'autre" not in text


def test_marking_one_as_read(client, db):
    member = make_user(db)
    row = note(db, member)

    response = client.post(f"{URL}/{row.id}/read", headers=auth_headers(member))

    assert response.status_code == 200
    db.refresh(row)
    assert row.read_at is not None
    assert client.get(URL, headers=auth_headers(member)).json()["data"]["unreadCount"] == 0


def test_marking_someone_elses_notification_is_a_404_and_changes_nothing(client, db):
    row = note(db, make_user(db))

    assert client.post(f"{URL}/{row.id}/read", headers=auth_headers(make_user(db))).status_code == 404
    db.refresh(row)
    assert row.read_at is None
    assert client.post(f"{URL}/{uuid.uuid4()}/read", headers=auth_headers(make_user(db))).status_code == 404


def test_mark_everything_as_read(client, db):
    member, other = make_user(db), make_user(db)
    note(db, member), note(db, member)
    theirs = note(db, other)

    response = client.post(f"{URL}/read-all", headers=auth_headers(member))

    assert response.json()["data"]["updated"] == 2
    db.refresh(theirs)
    assert theirs.read_at is None


def test_anonymous_cannot_read(client):
    assert client.get(URL).status_code in (401, 403)


# --- preferences -----------------------------------------------------------------------------------------------------


def test_every_type_is_listed_with_its_label_and_email_on_by_default(client, db):
    prefs = client.get(f"{URL}/preferences", headers=auth_headers(make_user(db))).json()["data"]

    assert {p["type"] for p in prefs} == set(NOTIFICATION_TYPES)
    assert all(p["label"] and p["description"] for p in prefs)
    optional = [p for p in prefs if not p["mandatory"]]
    assert optional and all(p["emailEnabled"] is True for p in optional)
    assert {"session_reminder_24h", "session_new", "session_feedback_reminder"} <= {p["type"] for p in optional}


def test_a_member_turns_a_type_off_and_back_on(client, db):
    member = make_user(db)

    assert opt_out(client, member, "poll_created").status_code == 200
    prefs = {p["type"]: p for p in client.get(f"{URL}/preferences", headers=auth_headers(member)).json()["data"]}
    assert prefs["poll_created"]["emailEnabled"] is False and prefs["session_new"]["emailEnabled"] is True

    client.put(f"{URL}/preferences/poll_created", json={"emailEnabled": True}, headers=auth_headers(member))
    prefs = {p["type"]: p for p in client.get(f"{URL}/preferences", headers=auth_headers(member)).json()["data"]}
    assert prefs["poll_created"]["emailEnabled"] is True


def test_preferences_are_per_member(client, db):
    one, two = make_user(db), make_user(db)

    opt_out(client, one, "poll_created")

    prefs = {p["type"]: p for p in client.get(f"{URL}/preferences", headers=auth_headers(two)).json()["data"]}
    assert prefs["poll_created"]["emailEnabled"] is True


def test_mandatory_mails_cannot_be_turned_off(client, db):
    mandatory = [key for key, meta in NOTIFICATION_TYPES.items() if meta["mandatory"]]
    assert mandatory  # account and security mails

    for key in mandatory:
        assert opt_out(client, make_user(db), key).status_code == 422


def test_an_unknown_type_is_a_404(client, db):
    assert opt_out(client, make_user(db), "nope").status_code == 404


# --- announcements honour the preferences -----------------------------------------------------------------------------------


def test_recipients_exclude_the_members_who_opted_out(client, db):
    keeps, leaves = make_user(db), make_user(db)
    opt_out(client, leaves, "poll_created")

    emails = {r.email for r in active_member_recipients(db, notification_type="poll_created")}

    assert keeps.email in emails and leaves.email not in emails
    everyone = {r.email for r in active_member_recipients(db)}
    assert leaves.email in everyone  # without a type, nobody is filtered


def test_announcing_records_in_app_for_everybody_and_returns_only_the_email_recipients(client, db):
    keeps, leaves = make_user(db), make_user(db)
    make_user(db, role="guest")
    opt_out(client, leaves, "poll_created")

    recipients = announce_to_members(db, "poll_created", "Nouveau sondage", "Votez avant vendredi", link="/polls/1")

    assert {r.email for r in recipients} == {keeps.email}
    rows = db.query(Notification).filter_by(type="poll_created").all()
    assert {r.user_id for r in rows} == {keeps.id, leaves.id}  # the opted out still see it in the app
    assert all(r.title == "Nouveau sondage" and r.link == "/polls/1" and r.read_at is None for r in rows)


def test_announcing_an_unknown_type_is_a_programming_error(db):
    with pytest.raises(KeyError):
        announce_to_members(db, "nope", "x", "y")


def test_notify_one_person_sends_the_mail_only_when_allowed(client, db, sent_emails):
    on, off = make_user(db), make_user(db)
    opt_out(client, off, "session_new")
    service = NotificationService(db)

    emailed_on = service.notify(on, "session_new", "Nouvelle séance", "Une séance est ouverte")
    emailed_off = service.notify(off, "session_new", "Nouvelle séance", "Une séance est ouverte")

    assert (emailed_on, emailed_off) == (True, False)
    assert [m["to_email"] for m in sent_emails] == [on.email]
    assert db.query(Notification).count() == 2


def test_a_mandatory_type_is_always_mailed(db, sent_emails):
    member = make_user(db)
    mandatory = next(key for key, meta in NOTIFICATION_TYPES.items() if meta["mandatory"])
    db.add(NotificationPreference(user_id=member.id, type=mandatory, email_enabled=False))
    db.commit()

    assert NotificationService(db).notify(member, mandatory, "Sécurité", "Message") is True


def test_a_poll_announcement_respects_the_choice_of_each_member(client, db, sent_emails):
    admin = make_user(db, role="admin")
    keeps, leaves = make_user(db), make_user(db)
    opt_out(client, leaves, "poll_created")

    response = client.post(
        "/api/v1/polls",
        json={"title": "Sondage", "startDate": date.today().isoformat(), "questions": [{"question": "Q ?", "options": [{"label": "A"}, {"label": "B"}]}]},
        headers=auth_headers(admin),
    )

    assert response.status_code == 200, response.text
    mailed = {m["to_email"] for m in sent_emails}
    assert keeps.email in mailed and admin.email in mailed and leaves.email not in mailed
    assert db.query(Notification).filter_by(user_id=leaves.id, type="poll_created").count() == 1


def test_a_questionnaire_publication_respects_the_choice_of_each_member(client, db, sent_emails):
    from app.models.questionnaire import Questionnaire

    admin = make_user(db, role="admin")
    keeps, leaves = make_user(db), make_user(db)
    opt_out(client, leaves, "questionnaire_published")
    questionnaire = Questionnaire(id=uuid.uuid4(), title="Enquête", status="draft")
    db.add(questionnaire)
    db.commit()

    client.patch(f"/api/v1/questionnaires/{questionnaire.id}", json={"status": "published"}, headers=auth_headers(admin))

    mailed = {m["to_email"] for m in sent_emails}
    assert keeps.email in mailed and leaves.email not in mailed
    assert db.query(Notification).filter_by(user_id=leaves.id, type="questionnaire_published").count() == 1


def test_a_theme_window_closing_respects_the_choice_of_each_member(client, db, sent_emails):
    from app.models.theme import ThemeProposalWindow

    admin = make_user(db, role="admin")
    keeps, leaves = make_user(db), make_user(db)
    opt_out(client, leaves, "theme_window")
    window = ThemeProposalWindow(
        id=uuid.uuid4(), start_date=datetime.utcnow() - timedelta(days=1), end_date=datetime.utcnow() + timedelta(days=5),
        is_active=True, created_by=admin.id,
    )
    db.add(window)
    db.commit()

    client.post(f"/api/v1/themes/window/{window.id}/close", headers=auth_headers(admin))

    mailed = {m["to_email"] for m in sent_emails}
    assert keeps.email in mailed and leaves.email not in mailed


# --- housekeeping ---------------------------------------------------------------------------------------------------------


def test_old_read_notifications_are_purged_and_the_rest_kept(db):
    member = make_user(db)
    old_read = note(db, member, "old read", read=True, age_days=200)
    old_unread = note(db, member, "old unread", age_days=200)
    recent_read = note(db, member, "recent read", read=True, age_days=10)

    purged = NotificationService(db).purge_old()

    assert purged == 1
    remaining = {n.title for n in db.query(Notification).all()}
    assert remaining == {"old unread", "recent read"}


def test_the_purge_is_a_registered_job(db):
    import app.main  # noqa: F401
    from app.services import scheduler

    member = make_user(db)
    note(db, member, read=True, age_days=300)

    outcomes = scheduler.run_jobs(db, only="purge_notifications")

    assert outcomes["purge_notifications"].detail == {"purged": 1}
