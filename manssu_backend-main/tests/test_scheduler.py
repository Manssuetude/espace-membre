"""EM-010: one cron entrypoint runs every registered scheduled job, isolated from each other."""
from datetime import datetime

import pytest

from app.core.config import settings
from app.services import scheduler

SECRET = "test-cron-secret"


@pytest.fixture(autouse=True)
def empty_registry(monkeypatch):
    """Tests register their own jobs on a clean registry, whatever the app registers for real."""
    monkeypatch.setattr(scheduler, "_JOBS", {})


@pytest.fixture
def cron_secret(monkeypatch):
    monkeypatch.setattr(settings, "CRON_SECRET", SECRET)
    return {"Authorization": f"Bearer {SECRET}"}


# --- registry and runner ------------------------------------------------------------------------


def test_registered_jobs_all_run_with_db_and_time(db):
    seen = {}

    @scheduler.cron_job("first")
    def first(session, now):
        seen["first"] = (session is db, isinstance(now, datetime))
        return {"sent": 2}

    @scheduler.cron_job("second")
    def second(session, now):
        seen["second"] = True

    outcomes = scheduler.run_jobs(db)

    assert seen == {"first": (True, True), "second": True}
    assert outcomes["first"] == scheduler.JobOutcome(ok=True, detail={"sent": 2}, error=None)
    assert outcomes["second"].ok is True


def test_a_failing_job_does_not_stop_the_others(db):
    ran = []

    @scheduler.cron_job("broken")
    def broken(session, now):
        raise RuntimeError("boom")

    @scheduler.cron_job("healthy")
    def healthy(session, now):
        ran.append("healthy")

    outcomes = scheduler.run_jobs(db)

    assert ran == ["healthy"]
    assert outcomes["broken"].ok is False
    assert "boom" in outcomes["broken"].error
    assert outcomes["healthy"].ok is True


def test_a_failing_job_does_not_poison_the_session_of_the_next_one(db):
    from tests.conftest import make_user

    @scheduler.cron_job("a_breaks_mid_transaction")
    def breaks(session, now):
        session.add(__import__("app.models.user", fromlist=["User"]).User(email="x@example.com"))  # NOT NULL violation
        session.flush()

    @scheduler.cron_job("b_still_uses_the_db")
    def uses_db(session, now):
        make_user(session)
        return {"ok": True}

    outcomes = scheduler.run_jobs(db)

    assert outcomes["a_breaks_mid_transaction"].ok is False
    assert outcomes["b_still_uses_the_db"].ok is True


def test_only_one_job_can_be_selected(db):
    ran = []
    scheduler.cron_job("one")(lambda session, now: ran.append("one"))
    scheduler.cron_job("two")(lambda session, now: ran.append("two"))

    outcomes = scheduler.run_jobs(db, only="two")

    assert ran == ["two"]
    assert list(outcomes) == ["two"]


def test_unknown_job_name_is_an_error(db):
    with pytest.raises(scheduler.UnknownJob):
        scheduler.run_jobs(db, only="nope")


def test_registering_the_same_name_twice_is_refused():
    scheduler.cron_job("dup")(lambda session, now: None)

    with pytest.raises(ValueError):
        scheduler.cron_job("dup")(lambda session, now: None)


# --- endpoint --------------------------------------------------------------------------------------


def test_cron_requires_the_secret(client, cron_secret):
    assert client.get("/api/v1/cron/tick").status_code == 401
    assert client.get("/api/v1/cron/tick", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_cron_is_closed_when_no_secret_is_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "CRON_SECRET", "")

    assert client.get("/api/v1/cron/tick", headers={"Authorization": "Bearer "}).status_code == 401
    assert client.get("/api/v1/cron/tick").status_code == 401


def test_cron_runs_the_jobs_for_vercel_get_and_manual_post(client, cron_secret):
    calls = []
    scheduler.cron_job("job")(lambda session, now: calls.append(1) or {"n": 1})

    get = client.get("/api/v1/cron/tick", headers=cron_secret)
    post = client.post("/api/v1/cron/tick", headers=cron_secret)

    assert get.status_code == post.status_code == 200
    assert get.json()["data"]["job"] == {"ok": True, "detail": {"n": 1}, "error": None}
    assert len(calls) == 2


def test_cron_reports_a_failing_job_with_a_500_so_vercel_shows_it(client, cron_secret):
    scheduler.cron_job("broken")(lambda session, now: 1 / 0)
    scheduler.cron_job("fine")(lambda session, now: {"done": True})

    response = client.get("/api/v1/cron/tick", headers=cron_secret)

    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    assert body["data"]["broken"]["ok"] is False
    assert body["data"]["fine"]["ok"] is True


def test_cron_can_run_one_named_job(client, cron_secret):
    ran = []
    scheduler.cron_job("one")(lambda session, now: ran.append("one"))
    scheduler.cron_job("two")(lambda session, now: ran.append("two"))

    response = client.post("/api/v1/cron/tick?job=one", headers=cron_secret)

    assert response.status_code == 200
    assert ran == ["one"]


def test_cron_unknown_job_is_a_404(client, cron_secret):
    assert client.post("/api/v1/cron/tick?job=nope", headers=cron_secret).status_code == 404


def test_cron_with_no_job_registered_is_a_clean_200(client, cron_secret):
    response = client.get("/api/v1/cron/tick", headers=cron_secret)

    assert response.status_code == 200
    assert response.json()["data"] == {}
