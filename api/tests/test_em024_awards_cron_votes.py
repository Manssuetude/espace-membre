"""EM-024: the Awards calendar is run by the Espace Bureau (EB-036).

- The automatic e-mails of the cron (teasing, openings, J-1 reminder) no longer leave from the
  EM unless AWARDS_CRON_EMAILS_ENABLED is on (off by default); the cron still purges sessions.
- Votes are counted on award_votes; award_candidates.votes (EB table) is neither read nor written.
"""
from datetime import datetime, timedelta

from app.core.config import settings as app_settings
from app.models.award import AwardCandidate, AwardVote
from app.services.award_service import AwardService
from app.services.email_service import ResendEmailService
from tests.conftest import auth_headers, make_award_manager_commission_member, make_user
from tests.test_awards import get_settings, make_candidate, make_category, open_vote


def test_the_switch_is_off_by_default():
    assert type(app_settings).model_fields["AWARDS_CRON_EMAILS_ENABLED"].default is False


def test_the_cron_sends_no_awards_email_when_off(client, db, mocker):
    mocker.patch.object(app_settings, "AWARDS_CRON_EMAILS_ENABLED", False)
    mocker.patch.object(app_settings, "CRON_SECRET", "test-secret")
    teasing = mocker.patch.object(ResendEmailService, "send_award_teasing_started_email", return_value=True)
    reminder = mocker.patch.object(ResendEmailService, "send_award_vote_reminder_email", return_value=True)
    settings = get_settings(db)
    settings.email_mode = "on"
    settings.teasing_start_at = datetime.utcnow() - timedelta(hours=1)
    settings.teasing_email_sent_at = None
    settings.vote_start_at = datetime.utcnow() - timedelta(days=1)
    settings.vote_end_at = datetime.utcnow() + timedelta(hours=20)
    db.commit()
    make_category(db, nominations_open=False)
    make_user(db)

    response = client.get("/api/v1/awards/cron/tick", headers={"Authorization": "Bearer test-secret"})

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["skipped"] == "awards cron emails disabled"
    assert "member_sessions_purged" in data
    assert teasing.call_count == 0 and reminder.call_count == 0
    db.refresh(settings)
    assert settings.teasing_email_sent_at is None


def test_the_cron_sends_them_when_on(db, mocker):
    mocker.patch.object(app_settings, "AWARDS_CRON_EMAILS_ENABLED", True)
    teasing = mocker.patch.object(ResendEmailService, "send_award_teasing_started_email", return_value=True)
    settings = get_settings(db)
    settings.email_mode = "on"
    settings.teasing_start_at = datetime.utcnow() - timedelta(hours=1)
    settings.teasing_email_sent_at = None
    db.commit()
    make_user(db)

    AwardService(db).run_cron_tick()

    assert teasing.call_count == 1


def test_a_vote_is_a_row_of_award_votes_and_leaves_the_counter_alone(client, db):
    open_vote(db)
    category = make_category(db, nominations_open=False)
    candidate = make_candidate(db, category, make_user(db))
    voter = make_user(db)

    response = client.post(
        f"/api/v1/awards/categories/{category.id}/vote",
        json={"candidateId": str(candidate.id)},
        headers=auth_headers(voter),
    )

    assert response.status_code == 200, response.text
    assert db.query(AwardVote).filter(AwardVote.candidate_id == candidate.id).count() == 1
    db.expire_all()
    assert db.get(AwardCandidate, candidate.id).votes == 0


def test_results_are_counted_on_award_votes(client, db):
    category = make_category(db, nominations_open=False)
    winner, other = make_user(db), make_user(db)
    make_candidate(db, category, winner, votes=3)
    make_candidate(db, category, other, votes=1)
    # A stale counter in award_candidates is ignored.
    db.query(AwardCandidate).filter(AwardCandidate.category_id == category.id).update({"votes": 99})
    category.results_published_at = datetime.utcnow() - timedelta(minutes=5)
    db.commit()

    manager = make_award_manager_commission_member(db)

    response = client.get("/api/v1/awards/categories", headers=auth_headers(manager))

    found = {c["id"]: c for c in response.json()["data"]}[str(category.id)]
    assert sorted((c["votes"], c["percentage"]) for c in found["candidates"]) == [(1, 25.0), (3, 75.0)]
