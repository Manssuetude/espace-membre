"""EM-029: an alert after 3 consecutive absences, with a follow-up field (has an admin
contacted the person?). Runs as a scheduled job, idempotent, based on the presence history."""
import uuid
from datetime import date, datetime, time, timedelta

import pytest

from app.models.absence_alert import AbsenceAlert
from app.models.attendance import Attendance
from app.models.audit_log import AuditLog
from app.models.commission import Commission, CommissionMember
from app.models.session import Session as SessionModel
from app.services import scheduler
from app.services.absence_alert_service import ABSENCE_STREAK, AbsenceAlertService
from tests.conftest import auth_headers, make_user

TODAY = date.today()


@pytest.fixture
def staff(db):
    """Someone present at every séance, so each one counts as a séance where presence was taken."""
    return make_user(db, role="admin")


def make_session(db, days_ago, staff, title=None, tracked=True):
    session = SessionModel(
        id=uuid.uuid4(),
        title=title or f"Séance J-{days_ago}",
        type="workshop",
        date=TODAY - timedelta(days=days_ago),
        start_time=time(19, 0),
        end_time=time(21, 0),
        max_participants=30,
        registered=0,
        status="completed",
    )
    db.add(session)
    db.commit()
    if tracked:
        mark(db, session, staff, present=True)
    return session


def mark(db, session, user, present=True):
    db.add(Attendance(session_id=session.id, user_id=user.id, present=present, method="manual"))
    db.commit()


def member_since_long_ago(db):
    member = make_user(db)
    member.member_since = datetime.utcnow() - timedelta(days=365)
    db.commit()
    return member


def sessions_oldest_first(db, staff, count):
    return [make_session(db, days_ago, staff) for days_ago in range(count * 7, 0, -7)]


def alerts(db):
    return db.query(AbsenceAlert).all()


# --- when an alert is raised ------------------------------------------------------------------------


def test_three_consecutive_absences_raise_an_alert(db, staff):
    member = member_since_long_ago(db)
    sessions_oldest_first(db, staff, ABSENCE_STREAK)

    result = AbsenceAlertService(db).run()

    (alert,) = alerts(db)
    assert alert.user_id == member.id
    assert alert.consecutive_absences == 3
    assert alert.followed_up is False
    assert result == {"created": 1, "updated": 0}


def test_two_absences_are_not_enough(db, staff):
    member_since_long_ago(db)
    sessions_oldest_first(db, staff, 2)

    AbsenceAlertService(db).run()

    assert alerts(db) == []


def test_a_presence_in_between_breaks_the_streak(db, staff):
    member = member_since_long_ago(db)
    s1, s2, s3, s4, s5 = sessions_oldest_first(db, staff, 5)
    mark(db, s3, member, present=True)

    AbsenceAlertService(db).run()

    assert alerts(db) == []  # absent, absent, present, absent, absent: only 2 since the last presence


def test_the_streak_counts_back_from_the_latest_séance(db, staff):
    member = member_since_long_ago(db)
    s1, s2, s3, s4 = sessions_oldest_first(db, staff, 4)
    mark(db, s1, member, present=True)

    AbsenceAlertService(db).run()

    (alert,) = alerts(db)
    assert alert.consecutive_absences == 3
    assert alert.last_session_id == s4.id


def test_a_correction_to_absent_counts_as_an_absence(db, staff):
    member = member_since_long_ago(db)
    sessions = sessions_oldest_first(db, staff, 3)
    for session in sessions:
        mark(db, session, member, present=False)

    AbsenceAlertService(db).run()

    assert len(alerts(db)) == 1


# --- which séances and which people count ---------------------------------------------------------------


def test_séances_where_presence_was_never_taken_do_not_count(db, staff):
    member_since_long_ago(db)
    for days_ago in (21, 14, 7):
        make_session(db, days_ago, staff, tracked=False)

    AbsenceAlertService(db).run()

    assert alerts(db) == []


def test_séances_before_the_person_joined_do_not_count(db, staff):
    member = make_user(db)
    member.member_since = datetime.utcnow() - timedelta(days=10)
    db.commit()
    for days_ago in (28, 21, 14, 7):
        make_session(db, days_ago, staff)

    AbsenceAlertService(db).run()

    assert alerts(db) == []  # only 1 séance since joining (J-7), the three older ones predate them


def test_future_and_cancelled_séances_do_not_count(db, staff):
    member_since_long_ago(db)
    sessions_oldest_first(db, staff, 2)
    future = make_session(db, -3, staff)
    cancelled = make_session(db, 1, staff)
    cancelled.status = "cancelled"
    db.commit()

    AbsenceAlertService(db).run()

    assert alerts(db) == []
    assert future is not None


def test_guests_and_suspended_members_are_never_alerted(db, staff):
    guest = make_user(db, role="guest")
    suspended = make_user(db, status="suspended")
    for person in (guest, suspended):
        person.member_since = datetime.utcnow() - timedelta(days=365)
    db.commit()
    sessions_oldest_first(db, staff, 3)

    AbsenceAlertService(db).run()

    assert alerts(db) == []


# --- one alert per streak ----------------------------------------------------------------------------------


def test_running_twice_does_not_duplicate(db, staff):
    member_since_long_ago(db)
    sessions_oldest_first(db, staff, 3)
    service = AbsenceAlertService(db)

    service.run()
    second = service.run()

    assert len(alerts(db)) == 1
    assert second == {"created": 0, "updated": 0}


def test_a_longer_streak_updates_the_same_alert(db, staff):
    member = member_since_long_ago(db)
    sessions_oldest_first(db, staff, 3)
    service = AbsenceAlertService(db)
    service.run()

    make_session(db, 0, staff)  # a fourth séance the member missed
    result = service.run()

    (alert,) = alerts(db)
    assert alert.consecutive_absences == 4
    assert result == {"created": 0, "updated": 1}


def test_a_new_streak_after_coming_back_is_a_new_alert(db, staff):
    member = member_since_long_ago(db)
    for days_ago in (70, 63, 56):
        make_session(db, days_ago, staff)
    service = AbsenceAlertService(db)
    service.run()

    comeback = make_session(db, 49, staff)
    mark(db, comeback, member, present=True)
    for days_ago in (42, 35, 28):
        make_session(db, days_ago, staff)
    result = service.run()

    assert len(alerts(db)) == 2
    assert result == {"created": 1, "updated": 0}


# --- follow-up -------------------------------------------------------------------------------------------


def alert_for(db, staff):
    member = member_since_long_ago(db)
    sessions_oldest_first(db, staff, 3)
    AbsenceAlertService(db).run()
    return member, alerts(db)[0]


def test_admins_list_open_alerts_with_the_person_and_the_streak(client, db, staff):
    member, alert = alert_for(db, staff)

    response = client.get("/api/v1/attendance/absence-alerts", headers=auth_headers(staff))

    assert response.status_code == 200
    (row,) = response.json()["data"]
    assert row["id"] == str(alert.id)
    assert row["userId"] == str(member.id)
    assert row["name"] == f"{member.first_name} {member.last_name}"
    assert row["consecutiveAbsences"] == 3
    assert row["followedUp"] is False
    assert row["lastSessionTitle"]


def test_followed_up_alerts_are_hidden_unless_asked(client, db, staff):
    _, alert = alert_for(db, staff)
    client.patch(
        f"/api/v1/attendance/absence-alerts/{alert.id}",
        json={"followedUp": True, "note": "Appelé, de retour la semaine prochaine"},
        headers=auth_headers(staff),
    )

    open_alerts = client.get("/api/v1/attendance/absence-alerts", headers=auth_headers(staff)).json()["data"]
    everything = client.get("/api/v1/attendance/absence-alerts?includeFollowedUp=true", headers=auth_headers(staff)).json()["data"]

    assert open_alerts == []
    assert everything[0]["followedUp"] is True
    assert everything[0]["followUpNote"] == "Appelé, de retour la semaine prochaine"
    assert everything[0]["followedUpBy"] == staff.email


def test_following_up_is_recorded_with_who_and_when_and_traced(client, db, staff):
    _, alert = alert_for(db, staff)
    db.query(AuditLog).delete()
    db.commit()

    client.patch(
        f"/api/v1/attendance/absence-alerts/{alert.id}", json={"followedUp": True}, headers=auth_headers(staff)
    )

    db.refresh(alert)
    assert alert.followed_up is True
    assert alert.followed_up_by == staff.id
    assert alert.followed_up_at is not None
    (entry,) = db.query(AuditLog).all()
    assert entry.action == "attendance.alert_followed_up"
    assert entry.target_id == str(alert.user_id)


def test_a_follow_up_can_be_undone(client, db, staff):
    _, alert = alert_for(db, staff)
    url = f"/api/v1/attendance/absence-alerts/{alert.id}"
    client.patch(url, json={"followedUp": True}, headers=auth_headers(staff))

    client.patch(url, json={"followedUp": False}, headers=auth_headers(staff))

    db.refresh(alert)
    assert alert.followed_up is False and alert.followed_up_by is None and alert.followed_up_at is None


def test_following_up_an_unknown_alert_is_a_404(client, db, staff):
    response = client.patch(
        f"/api/v1/attendance/absence-alerts/{uuid.uuid4()}", json={"followedUp": True}, headers=auth_headers(staff)
    )

    assert response.status_code == 404


def test_plain_members_cannot_see_or_update_alerts(client, db, staff):
    _, alert = alert_for(db, staff)
    plain = make_user(db)

    assert client.get("/api/v1/attendance/absence-alerts", headers=auth_headers(plain)).status_code == 403
    assert client.patch(
        f"/api/v1/attendance/absence-alerts/{alert.id}", json={"followedUp": True}, headers=auth_headers(plain)
    ).status_code == 403


def test_the_secretary_can_follow_up(client, db, staff):
    _, alert = alert_for(db, staff)
    secretary = make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Secrétariat", status="active")
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=secretary.id))
    db.commit()

    response = client.get("/api/v1/attendance/absence-alerts", headers=auth_headers(secretary))

    assert response.status_code == 200


# --- scheduling -------------------------------------------------------------------------------------------


def test_the_check_is_registered_as_a_scheduled_job():
    import app.main  # noqa: F401  (importing the app registers the jobs)

    assert "absence_alerts" in scheduler._JOBS


def test_the_scheduled_job_runs_the_check(db, staff):
    import app.main  # noqa: F401

    member_since_long_ago(db)
    sessions_oldest_first(db, staff, 3)

    outcomes = scheduler.run_jobs(db, only="absence_alerts")

    assert outcomes["absence_alerts"].ok is True
    assert outcomes["absence_alerts"].detail == {"created": 1, "updated": 0}
