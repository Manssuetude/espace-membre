"""EM-101: dashboard data in two levels, every figure traceable to the list it counts."""
import uuid
from datetime import date, datetime, time, timedelta

import pytest

from app.models.absence_alert import AbsenceAlert
from app.models.attendance import Attendance
from app.models.commission import Commission, CommissionMember
from app.models.guest_decision import GuestDecision
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.theme import Theme
from tests.conftest import auth_headers, make_user

LEVEL1 = "/api/v1/pilotage/association"
LEVEL2 = "/api/v1/pilotage/secretariat"


def in_commission(db, name, user):
    commission = db.query(Commission).filter_by(name=name).first()
    if commission is None:
        commission = Commission(id=uuid.uuid4(), name=name, status="active")
        db.add(commission)
        db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=user.id))
    db.commit()
    return user


def make_session(db, days_ago, status="completed", rate=None, grade=None, title=None):
    session = SessionModel(
        id=uuid.uuid4(), title=title or f"Séance J-{days_ago}", type="workshop", date=date.today() - timedelta(days=days_ago),
        start_time=time(19, 0), end_time=time(21, 0), max_participants=30, registered=0, status=status,
        attendance_rate=rate, average_grade=grade,
    )
    db.add(session)
    db.commit()
    return session


@pytest.fixture
def admin(db):
    return make_user(db, role="admin")


def get(client, user, url):
    response = client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    return response.json()["data"]


# --- who can read --------------------------------------------------------------------------------------------------


def test_level_1_is_for_admins_and_the_bureau(client, db, admin):
    bureau = in_commission(db, "Bureau", make_user(db))
    secretariat = in_commission(db, "Secrétariat", make_user(db))

    assert client.get(LEVEL1, headers=auth_headers(admin)).status_code == 200
    assert client.get(LEVEL1, headers=auth_headers(bureau)).status_code == 200
    assert client.get(LEVEL1, headers=auth_headers(secretariat)).status_code == 403
    assert client.get(LEVEL1, headers=auth_headers(make_user(db))).status_code == 403


def test_level_2_is_for_admins_the_secretariat_and_the_bureau(client, db, admin):
    for name in ("Secrétariat", "Bureau"):
        assert client.get(LEVEL2, headers=auth_headers(in_commission(db, name, make_user(db)))).status_code == 200
    assert client.get(LEVEL2, headers=auth_headers(admin)).status_code == 200
    assert client.get(LEVEL2, headers=auth_headers(in_commission(db, "Communication", make_user(db)))).status_code == 403
    assert client.get(LEVEL2).status_code in (401, 403)


# --- level 1 ---------------------------------------------------------------------------------------------------------


def test_member_counters_use_the_shared_definition_and_open_their_list(client, db, admin):
    make_user(db), make_user(db, status="suspended"), make_user(db, status="left"), make_user(db, status="deleted")
    make_user(db, role="guest")

    members = get(client, admin, LEVEL1)["members"]

    assert members["active"] == {"value": 2, "drilldown": "/api/v1/members?status=active", "alert": False}
    assert members["suspended"]["value"] == 1 and members["suspended"]["alert"] is True
    assert members["left"]["value"] == 1 and members["guests"]["value"] == 1
    assert members["suspended"]["drilldown"] == "/api/v1/members?status=suspended"


def test_session_indicators(client, db, admin):
    make_session(db, 10, rate=80, grade=4.0)
    make_session(db, 20, rate=60, grade=5.0)
    make_session(db, 400, rate=10, grade=1.0)  # too old
    make_session(db, 5, status="cancelled")
    upcoming = make_session(db, -7, status="upcoming")
    assert upcoming is not None

    sessions = get(client, admin, LEVEL1)["sessions"]

    assert sessions["heldLast12Months"]["value"] == 2
    assert sessions["upcoming"]["value"] == 1
    assert sessions["averageAttendanceRate"]["value"] == 70.0
    assert sessions["averageGrade"]["value"] == 4.5


def test_indicators_with_no_data_are_null_not_zero(client, db, admin):
    sessions = get(client, admin, LEVEL1)["sessions"]

    assert sessions["averageAttendanceRate"]["value"] is None and sessions["averageGrade"]["value"] is None


def test_content_and_commission_indicators(client, db, admin):
    from app.models.resource import Resource

    db.add(Resource(id=uuid.uuid4(), title="A", description="d", type="file", link="https://x.example", status="approved"))
    db.add(Resource(id=uuid.uuid4(), title="B", description="d", type="file", link="https://x.example", status="pending"))
    db.add(Theme(id=uuid.uuid4(), title="T", description="d", status="pending"))
    db.add(Commission(id=uuid.uuid4(), name="Sans chef", status="active"))
    db.add(Commission(id=uuid.uuid4(), name="Avec chef", status="active", leader_id=admin.id))
    db.add(Commission(id=uuid.uuid4(), name="Archivée", status="archived"))
    db.commit()

    data = get(client, admin, LEVEL1)

    assert data["content"]["approvedResources"]["value"] == 1
    assert data["content"]["resourcesToReview"] == {"value": 1, "drilldown": "/api/v1/resources/pending", "alert": True}
    assert data["content"]["themesToReview"]["value"] == 1
    assert data["commissions"]["active"]["value"] == 2
    assert data["commissions"]["withoutLeader"]["value"] == 1 and data["commissions"]["withoutLeader"]["alert"] is True


def test_an_alert_metric_at_zero_is_not_flagged(client, db, admin):
    data = get(client, admin, LEVEL1)

    assert data["content"]["resourcesToReview"]["value"] == 0 and data["content"]["resourcesToReview"]["alert"] is False


# --- level 2 ----------------------------------------------------------------------------------------------------------


def test_absence_alerts_count_open_and_followed_up(client, db, admin):
    member, other = make_user(db), make_user(db)
    session = make_session(db, 3)
    db.add(AbsenceAlert(user_id=member.id, streak_key="a", consecutive_absences=3, last_session_id=session.id))
    db.add(AbsenceAlert(user_id=other.id, streak_key="b", consecutive_absences=4, last_session_id=session.id, followed_up=True))
    db.commit()

    absences = get(client, admin, LEVEL2)["absences"]

    assert absences["openAlerts"] == {"value": 1, "drilldown": "/api/v1/attendance/absence-alerts", "alert": True}
    assert absences["followedUpAlerts"]["value"] == 1
    assert absences["followedUpAlerts"]["drilldown"].endswith("includeFollowedUp=true")


def test_guests_awaiting_a_decision_and_at_the_limit(client, db, admin):
    waiting = make_user(db, role="guest")
    at_limit = make_user(db, role="guest")
    decided = make_user(db, role="guest")
    for i in range(3):
        session = make_session(db, 30 - i * 7)
        db.add(SessionRegistration(session_id=session.id, user_id=at_limit.id, attended=True))
    db.add(GuestDecision(user_id=decided.id, decision="refused"))
    db.commit()
    assert waiting is not None

    guests = get(client, admin, LEVEL2)["guests"]

    assert guests["awaitingDecision"]["value"] == 2  # the waiting one and the one at the limit
    assert guests["atSessionLimit"]["value"] == 1
    assert guests["awaitingDecision"]["drilldown"] == "/api/v1/integration/guests?decision=pending"


def test_member_indicators(client, db, admin):
    complete = make_user(db)
    incomplete = make_user(db, complete=False)
    refuses = make_user(db)
    refuses.photo_refused = True
    refuses.video_refused = True
    db.commit()
    validated = make_user(db)
    db.add(GuestDecision(user_id=validated.id, decision="validated"))
    db.commit()
    assert complete is not None and incomplete is not None

    members = get(client, admin, LEVEL2)["members"]

    assert members["incompleteProfile"]["value"] == 1 and members["incompleteProfile"]["alert"] is True
    assert members["refusingPhoto"]["value"] == 1 and members["refusingVideo"]["value"] == 1
    assert members["toConfirm"]["value"] == 1


def test_recent_suspensions_and_removals_link_to_the_audit_trail(client, db, admin):
    member = make_user(db)
    client.post(f"/api/v1/users/{member.id}/suspend", headers=auth_headers(admin))
    other = make_user(db)
    client.post(f"/api/v1/members/{other.id}/remove", headers=auth_headers(admin))

    activity = get(client, admin, LEVEL2)["activity"]

    assert activity["suspensionsLast30Days"] == {"value": 1, "drilldown": "/api/v1/audit-log?action=user.suspended", "alert": False}
    assert activity["removalsLast30Days"]["value"] == 1


def test_the_attendance_trend_lists_the_tracked_séances_oldest_first(client, db, admin):
    first, second, untracked = make_session(db, 20, title="Première"), make_session(db, 10, title="Seconde"), make_session(db, 5, title="Sans suivi")
    people = [make_user(db) for _ in range(4)]
    for session, present in ((first, 2), (second, 3)):
        for index, person in enumerate(people):
            db.add(SessionRegistration(session_id=session.id, user_id=person.id))
            db.add(Attendance(session_id=session.id, user_id=person.id, present=index < present, method="manual"))
    db.commit()
    assert untracked is not None

    trend = get(client, admin, LEVEL2)["attendanceTrend"]

    assert [t["title"] for t in trend] == ["Première", "Seconde"]
    assert (trend[0]["present"], trend[0]["registered"], trend[0]["rate"]) == (2, 4, 50.0)
    assert trend[1]["rate"] == 75.0
    assert trend[0]["drilldown"] == f"/api/v1/attendance/sessions/{first.id}/records"


def test_the_trend_is_bounded_to_the_latest_séances(client, db, admin):
    person = make_user(db)
    for days_ago in range(1, 16):
        session = make_session(db, days_ago)
        db.add(Attendance(session_id=session.id, user_id=person.id, present=True, method="manual"))
    db.commit()

    trend = get(client, admin, LEVEL2)["attendanceTrend"]

    assert len(trend) == 12 and trend[-1]["title"] == "Séance J-1"


def test_every_drilldown_points_at_a_real_route(client, db, admin):
    from app.main import app

    routes = {route.path for route in app.routes}
    data = {**get(client, admin, LEVEL1), **get(client, admin, LEVEL2)}

    def walk(value):
        if isinstance(value, dict):
            if "drilldown" in value and value["drilldown"]:
                yield value["drilldown"]
            for item in value.values():
                yield from walk(item)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)

    for link in set(walk(data)):
        path = link.split("?")[0]
        assert any(r == path or ("{" in r and r.split("{")[0] and path.startswith(r.split("{")[0])) for r in routes), link
