"""EM-046: the people in charge of guests are alerted when a guest nears the limit of 3 séances
(2 attended) and when they reach it (3 attended). Once per level and guest."""
import uuid
from datetime import date, time, timedelta

import pytest

from app.models.commission import Commission, CommissionMember
from app.models.guest_decision import GuestDecision
from app.models.guest_limit_alert import GuestLimitAlert
from app.models.session import Session as SessionModel, SessionRegistration
from app.services import scheduler
from app.services.guest_limit_service import GuestLimitAlertService
from tests.conftest import make_user


def make_session(db, days_ago):
    session = SessionModel(
        id=uuid.uuid4(), title=f"Séance J-{days_ago}", type="workshop", date=date.today() - timedelta(days=days_ago),
        start_time=time(19, 0), end_time=time(21, 0), max_participants=30, registered=0, status="completed",
    )
    db.add(session)
    db.commit()
    return session


def guest_with(db, attended, first="Camille", last="Invitée"):
    guest = make_user(db, role="guest")
    guest.first_name, guest.last_name = first, last
    db.commit()
    for days_ago in range(attended):
        session = make_session(db, 30 - days_ago * 7)
        db.add(SessionRegistration(session_id=session.id, user_id=guest.id, attended=True))
    db.commit()
    return guest


def attend_one_more(db, guest, days_ago):
    session = make_session(db, days_ago)
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id, attended=True))
    db.commit()


@pytest.fixture
def integration_team(db):
    leader, member = make_user(db), make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Intégration", status="active", leader_id=leader.id)
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=member.id))
    db.commit()
    return leader, member


def mails_for(sent_emails, subject_part):
    return [m for m in sent_emails if subject_part in m["subject"]]


# --- levels ----------------------------------------------------------------------------------------------


def test_nothing_before_the_second_séance(db, integration_team, sent_emails):
    guest_with(db, 1)

    result = GuestLimitAlertService(db).run()

    assert result == {"alerts": 0, "emails": 0}
    assert sent_emails == []


def test_the_team_is_alerted_when_a_guest_has_attended_two_séances(db, integration_team, sent_emails):
    leader, member = integration_team
    guest_with(db, 2)

    result = GuestLimitAlertService(db).run()

    assert result == {"alerts": 1, "emails": 2}
    assert {m["to_email"] for m in sent_emails} == {leader.email, member.email}
    assert all("Camille Invitée" in m["subject"] for m in sent_emails)
    assert db.query(GuestLimitAlert).one().level == "approaching"


def test_the_team_is_alerted_again_when_the_limit_is_reached(db, integration_team, sent_emails):
    guest = guest_with(db, 2)
    service = GuestLimitAlertService(db)
    service.run()
    attend_one_more(db, guest, 1)

    result = service.run()

    assert result == {"alerts": 1, "emails": 2}
    assert sorted(a.level for a in db.query(GuestLimitAlert).all()) == ["approaching", "reached"]
    assert any("limite" in m["subject"].lower() for m in sent_emails[2:])


def test_a_guest_who_jumps_straight_to_three_only_raises_the_reached_alert(db, integration_team, sent_emails):
    guest_with(db, 3)

    GuestLimitAlertService(db).run()

    assert [a.level for a in db.query(GuestLimitAlert).all()] == ["reached"]


def test_running_again_sends_nothing_more(db, integration_team, sent_emails):
    guest_with(db, 2)
    service = GuestLimitAlertService(db)
    service.run()
    sent_before = len(sent_emails)

    assert service.run() == {"alerts": 0, "emails": 0}
    assert len(sent_emails) == sent_before


# --- who is alerted about whom -----------------------------------------------------------------------------


def test_guests_already_decided_are_ignored(db, integration_team, sent_emails):
    guest = guest_with(db, 3)
    db.add(GuestDecision(user_id=guest.id, decision="refused"))
    db.commit()

    assert GuestLimitAlertService(db).run() == {"alerts": 0, "emails": 0}


def test_members_and_suspended_guests_are_ignored(db, integration_team, sent_emails):
    member = guest_with(db, 3)
    member.role = "member"
    suspended = guest_with(db, 3)
    suspended.status = "suspended"
    db.commit()

    assert GuestLimitAlertService(db).run() == {"alerts": 0, "emails": 0}


def test_without_an_integration_team_nothing_is_sent_and_nothing_is_recorded(db, sent_emails):
    guest_with(db, 2)
    service = GuestLimitAlertService(db)

    assert service.run() == {"alerts": 0, "emails": 0}
    assert db.query(GuestLimitAlert).count() == 0

    commission = Commission(id=uuid.uuid4(), name="Intégration", status="active", leader_id=make_user(db).id)
    db.add(commission)
    db.commit()

    # Once somebody is in charge, the alert that could not go out is not lost
    assert service.run() == {"alerts": 1, "emails": 1}


def test_inactive_and_duplicate_recipients_are_dropped(db, sent_emails):
    leader = make_user(db)
    suspended = make_user(db, status="suspended")
    commission = Commission(id=uuid.uuid4(), name="Intégration", status="active", leader_id=leader.id)
    db.add(commission)
    db.commit()
    for user in (leader, suspended):  # the leader is also listed as a member
        db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=user.id))
    db.commit()
    guest_with(db, 2)

    result = GuestLimitAlertService(db).run()

    assert result == {"alerts": 1, "emails": 1}
    assert [m["to_email"] for m in sent_emails] == [leader.email]


def test_other_commissions_are_not_alerted(db, integration_team, sent_emails):
    outsider = make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Communication", status="active")
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=outsider.id))
    db.commit()
    guest_with(db, 2)

    GuestLimitAlertService(db).run()

    assert outsider.email not in {m["to_email"] for m in sent_emails}


def test_the_guest_name_cannot_inject_html_into_the_mail(db, integration_team, sent_emails):
    guest_with(db, 2, first="<script>alert(1)</script>", last="X")

    GuestLimitAlertService(db).run()

    assert "<script>" not in sent_emails[0]["html_content"]
    assert "&lt;script&gt;" in sent_emails[0]["html_content"]


# --- scheduling ----------------------------------------------------------------------------------------------


def test_the_job_is_registered(db, integration_team, sent_emails):
    import app.main  # noqa: F401  (importing the app registers the jobs)

    guest_with(db, 2)

    outcomes = scheduler.run_jobs(db, only="guest_limit_alerts")

    assert outcomes["guest_limit_alerts"].ok is True
    assert outcomes["guest_limit_alerts"].detail == {"alerts": 1, "emails": 2}
