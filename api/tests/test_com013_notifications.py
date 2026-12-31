"""COM-013: columns of public.notifications and the shared daily e-mail quota
(public.reserve_emails and public.release_emails, migration 5b7c9d1e3f20).

create_all makes no function: the fixture creates them with the SQL of the migration. The calls
go through app_engine, so as em_api when TEST_APP_DATABASE_URL is set (EXECUTE right).
"""
import importlib.util
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models.notification import EmailDailyCounter, Notification, NotificationPreference
from tests.conftest import app_engine, make_user, test_engine

MIGRATION = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "5b7c9d1e3f20_notifications_target_and_email_quota.py"


@pytest.fixture(scope="module", autouse=True)
def functions():
    spec = importlib.util.spec_from_file_location("com013", MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with test_engine.begin() as connection:
        connection.execute(text(migration.FUNCTIONS_SQL))
    yield
    with test_engine.begin() as connection:
        connection.execute(text("DROP FUNCTION IF EXISTS public.release_emails(integer, date)"))
        connection.execute(text("DROP FUNCTION IF EXISTS public.reserve_emails(integer, integer)"))


def today_utc():
    return datetime.now(timezone.utc).date()


def reserve(count, priority):
    with app_engine.begin() as connection:
        return connection.execute(text("SELECT public.reserve_emails(:c, :p)"), {"c": count, "p": priority}).scalar()


def release(count, day=None):
    with app_engine.begin() as connection:
        if day is None:
            connection.execute(text("SELECT public.release_emails(:c)"), {"c": count})
        else:
            connection.execute(text("SELECT public.release_emails(:c, :d)"), {"c": count, "d": day})


def counter(db):
    db.expire_all()
    return db.get(EmailDailyCounter, today_utc())


# ---------------------------------------------------------------- notifications columns


def test_defaults_target_em_and_source_eb(db):
    user = make_user(db)
    notification = Notification(recipient_id=user.id, domain="polls", type="poll_opened", title="Nouveau sondage")
    db.add(notification)
    db.commit()
    db.refresh(notification)
    assert (notification.target_app, notification.source_app) == ("em", "eb")
    assert notification.email_priority is None and notification.email_expires_at is None and notification.link_eb is None


def test_full_row_for_both_apps(db):
    user = make_user(db)
    db.add(Notification(
        recipient_id=user.id, domain="awards", type="award_vote_open", title="Le vote est ouvert",
        target_app="both", source_app="em", link="/awards", link_eb="/awards",
        email_priority=3, email_expires_at=datetime.now(timezone.utc) + timedelta(days=2),
    ))
    db.add(NotificationPreference(user_id=user.id, domain="awards"))
    db.commit()


@pytest.mark.parametrize("field, value", [
    ("target_app", "bureau"), ("source_app", "both"), ("email_priority", 1), ("email_priority", 5), ("domain", "dons"),
])
def test_values_outside_the_lists_are_refused(db, field, value):
    user = make_user(db)
    values = {"recipient_id": user.id, "domain": "sessions", "type": "t", "title": "Titre", field: value}
    db.add(Notification(**values))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# ---------------------------------------------------------------- daily quota


def test_each_priority_fills_the_day_up_to_its_ceiling(db):
    assert reserve(60, 4) == 50
    assert reserve(30, 3) == 15
    assert reserve(30, 2) == 15
    assert reserve(30, 1) == 20
    assert reserve(5, 1) == 0
    row = counter(db)
    assert (row.day, row.sent) == (today_utc(), 100)


def test_received_mails_count_in_the_quota(db):
    db.add(EmailDailyCounter(day=today_utc(), sent=0, received=45))
    db.commit()
    assert reserve(10, 4) == 5
    assert counter(db).sent == 5


MONTH_CEILINGS = {1: 3000, 2: 2800, 3: 2600, 4: 2400}


@pytest.mark.parametrize("priority", [1, 2, 3, 4])
def test_the_month_ceiling_counts_the_days_since_the_1st(db, priority):
    today = today_utc()
    if today.day == 1:
        pytest.skip("no earlier day in the month on the 1st")
    first = today.replace(day=1)
    # Earlier this month: 10 mails short of the month ceiling (sent + received).
    db.add(EmailDailyCounter(day=first, sent=MONTH_CEILINGS[priority] - 110, received=100))
    # Last month does not count.
    db.add(EmailDailyCounter(day=first - timedelta(days=1), sent=3000, received=500))
    db.commit()
    assert reserve(30, priority) == 10  # the month is the smaller room left (day: 50 or more)
    assert reserve(30, priority) == 0
    assert counter(db).sent == 10


def test_the_smaller_room_wins_day_or_month(db):
    today = today_utc()
    if today.day == 1:
        pytest.skip("no earlier day in the month on the 1st")
    db.add(EmailDailyCounter(day=today.replace(day=1), sent=2390))  # 10 left in the month for priority 4
    db.add(EmailDailyCounter(day=today, sent=45))  # 5 left in the day for priority 4
    db.commit()
    assert reserve(30, 4) == 0  # 2390 + 45 > 2400: the month is already full
    assert reserve(30, 3) == 20  # day: 65 - 45 = 20, month: 2600 - 2435 = 165


def test_zero_asked_writes_nothing_but_the_row(db):
    assert reserve(0, 2) == 0
    assert counter(db).sent == 0


def test_release_gives_places_back_never_below_zero(db):
    assert reserve(50, 4) == 50
    assert reserve(1, 4) == 0
    release(3)
    assert counter(db).sent == 47
    assert reserve(10, 4) == 3
    release(500)
    assert counter(db).sent == 0


def test_release_of_another_day_leaves_today_alone(db):
    yesterday = today_utc() - timedelta(days=1)
    db.add(EmailDailyCounter(day=yesterday, sent=10))
    db.commit()
    reserve(4, 2)
    release(2, yesterday)
    db.expire_all()
    assert db.get(EmailDailyCounter, yesterday).sent == 8
    assert counter(db).sent == 4


@pytest.mark.parametrize("count, priority", [(1, 0), (1, 5), (-1, 2), (None, 2)])
def test_bad_arguments_are_refused(count, priority):
    with pytest.raises(DBAPIError):
        reserve(count, priority)


def test_two_concurrent_reservations_never_exceed_the_quota(db):
    reserve(0, 1)  # the row of the day exists, both calls lock it
    results = []
    first = app_engine.connect()
    transaction = first.begin()
    results.append(first.execute(text("SELECT public.reserve_emails(60, 1)")).scalar())

    worker = threading.Thread(target=lambda: results.append(reserve(60, 1)))
    worker.start()
    worker.join(timeout=0.5)
    assert worker.is_alive(), "the second call must wait for the row lock"
    transaction.commit()
    first.close()
    worker.join(timeout=5)

    assert results == [60, 40]
    assert counter(db).sent == 100


def test_em_api_may_execute_the_functions():
    with test_engine.connect() as connection:
        if not connection.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'em_api'")).scalar():
            pytest.skip("no em_api role in this database")
        allowed = connection.execute(text(
            "SELECT has_function_privilege('em_api', 'public.reserve_emails(integer, integer)', 'EXECUTE') "
            "AND has_function_privilege('em_api', 'public.release_emails(integer, date)', 'EXECUTE')"
        )).scalar()
    assert allowed
