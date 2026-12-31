"""EM-012: grouped e-mails go out in Resend batches, one call per 100 recipients.

Resend is the fake of conftest.py (FakeResend): no real e-mail leaves these tests.
"""
import logging
import time

import pytest

from app.services.bulk_email_service import MAX_PER_BATCH, BulkEmailService
from tests.conftest import auth_headers, make_user

RESEND_LATENCY = 0.05  # seconds for one simulated call to Resend
MEMBERS = 40


# A grouped mail of the EM sent by a route: the opening of a theme proposal window, to every
# active member (the poll creation that the first version used left the EM with EM-026).
GROUPED_ROUTE = "/api/v1/themes/window/open"


def window_payload():
    return {"duration": 7}


@pytest.fixture
def admin_and_members(db):
    admin = make_user(db, role="admin")
    members = [make_user(db, role="member") for _ in range(MEMBERS)]
    return admin, members


def test_a_grouped_mail_answers_without_waiting_for_each_mail(client, db, resend, admin_and_members):
    admin, members = admin_and_members
    resend.latency = RESEND_LATENCY

    started = time.perf_counter()
    response = client.post(GROUPED_ROUTE, json=window_payload(), headers=auth_headers(admin))
    elapsed = time.perf_counter() - started

    assert response.status_code == 200, response.text
    # One call for the whole list, not one per recipient (41 calls = 2 s before EM-012).
    assert len(resend.calls) == 1
    assert len(resend.batch_calls) == 1
    assert elapsed < (MEMBERS + 1) * RESEND_LATENCY / 4


def test_each_recipient_is_handled_once(client, db, resend, admin_and_members):
    admin, members = admin_and_members
    guest = make_user(db, role="guest")
    suspended = make_user(db, role="member", status="suspended")

    response = client.post(GROUPED_ROUTE, json=window_payload(), headers=auth_headers(admin))
    assert response.status_code == 200

    expected = {admin.email} | {m.email for m in members}
    assert sorted(resend.recipients) == sorted(expected)  # each once
    assert guest.email not in resend.recipients
    assert suspended.email not in resend.recipients
    # Each message has one recipient: nobody sees the others' addresses.
    assert all(len(message["to"]) == 1 for message in resend.batch_calls[0]["json"])
    assert all(message["subject"] for message in resend.batch_calls[0]["json"])


def test_batches_hold_at_most_100_messages(db, resend):
    users = [make_user(db, role="member") for _ in range(MAX_PER_BATCH * 2 + 5)]

    result = BulkEmailService().send_to_each(
        "test",
        users,
        lambda mail, user: mail.send_theme_poll_created_email(
            to_email=user.email, to_name="Toto Durand", poll_title="T", poll_question="Q"
        ),
    )

    assert [len(call["json"]) for call in resend.batch_calls] == [100, 100, 5]
    assert sorted(resend.recipients) == sorted(u.email for u in users)
    assert (result.total, result.sent, result.failed) == (205, 205, 0)
    keys = {call["headers"]["Idempotency-Key"] for call in resend.batch_calls}
    assert len(keys) == 3
    assert all(call["headers"]["x-batch-validation"] == "permissive" for call in resend.batch_calls)


def test_a_refused_mail_does_not_stop_the_others(client, db, resend, admin_and_members, caplog):
    admin, members = admin_and_members
    refused = members[3]
    resend.refused = {refused.email}

    with caplog.at_level(logging.INFO):
        response = client.post(GROUPED_ROUTE, json=window_payload(), headers=auth_headers(admin))
    assert response.status_code == 200
    assert len(resend.recipients) == MEMBERS + 1  # every message was handed over

    logs = caplog.text
    assert "Grouped e-mail theme_window_opened: refused for" in logs  # the failure is logged...
    assert refused.email not in logs  # ...without the full address

    # The counts: one refused, the others sent.
    resend.calls.clear()
    result = BulkEmailService().send_to_each(
        "test",
        [admin, *members],
        lambda mail, user: mail.send_theme_poll_created_email(
            to_email=user.email, to_name="Toto Durand", poll_title="T", poll_question="Quelle date ?"
        ),
    )
    assert (result.failed, result.sent) == (1, MEMBERS)
    assert "Quelle date ?" not in caplog.text  # nor the content


def test_a_failed_batch_is_retried_once_with_the_same_key(db, resend):
    users = [make_user(db, role="member") for _ in range(3)]
    resend.fail_batches = 1

    result = BulkEmailService().send_to_each(
        "test",
        users,
        lambda mail, user: mail.send_theme_poll_created_email(
            to_email=user.email, to_name="Toto Durand", poll_title="T", poll_question="Q"
        ),
    )

    assert len(resend.batch_calls) == 2
    first, second = resend.batch_calls
    assert first["headers"]["Idempotency-Key"] == second["headers"]["Idempotency-Key"]
    assert result.sent == 3 and result.failed == 0


def test_a_batch_down_twice_does_not_stop_the_next_batches(db, resend, caplog):
    users = [make_user(db, role="member") for _ in range(MAX_PER_BATCH + 2)]
    resend.fail_batches = 2  # the first batch fails, then its retry fails too

    with caplog.at_level(logging.ERROR):
        result = BulkEmailService().send_to_each(
            "test",
            users,
            lambda mail, user: mail.send_theme_poll_created_email(
                to_email=user.email, to_name="Toto Durand", poll_title="T", poll_question="Q"
            ),
        )

    assert [len(call["json"]) for call in resend.batch_calls] == [100, 100, 2]
    assert (result.sent, result.failed) == (2, 100)
    assert "batch of 100 not sent (HTTP 500)" in caplog.text
    assert not any(u.email in caplog.text for u in users)


def test_a_template_error_skips_only_that_recipient(db, resend):
    users = [make_user(db, role="member") for _ in range(3)]

    def compose(mail, user):
        if user is users[1]:
            raise RuntimeError("broken template")
        mail.send_theme_poll_created_email(to_email=user.email, to_name="T", poll_title="T", poll_question="Q")

    result = BulkEmailService().send_to_each("test", users, compose)

    assert sorted(resend.recipients) == sorted([users[0].email, users[2].email])
    assert (result.total, result.sent, result.failed) == (3, 2, 1)


def test_no_call_without_api_key(db, resend, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "RESEND_API_KEY", "")
    users = [make_user(db, role="member") for _ in range(2)]

    result = BulkEmailService().send_to_each(
        "test",
        users,
        lambda mail, user: mail.send_theme_poll_created_email(
            to_email=user.email, to_name="T", poll_title="T", poll_question="Q"
        ),
    )

    assert resend.calls == []
    assert (result.sent, result.failed) == (0, 2)


@pytest.mark.parametrize(
    "kind", ["teasing", "nominations_open", "vote_open", "results_published"]
)
def test_awards_phase_mails_go_in_one_batch(db, resend, kind):
    from app.services.award_service import AwardService
    from tests.test_awards import get_settings

    settings = get_settings(db)
    settings.email_mode = "on"
    db.commit()
    members = [make_user(db, role="member") for _ in range(5)]

    result = AwardService(db)._send_award_phase_email(kind, settings)

    assert len(resend.batch_calls) == 1
    assert sorted(resend.recipients) == sorted(m.email for m in members)
    assert result["sent"] == 5


def test_no_test_sends_a_real_mail(resend):
    """The conftest fake replaces requests.post: a call elsewhere than Resend fails the test."""
    import requests

    with pytest.raises(AssertionError):
        requests.post("https://example.com/", json={})


# ----------------------------------------------------------------------
# EMAIL_ALLOWED_DOMAINS: recipient filter outside production
# ----------------------------------------------------------------------


@pytest.fixture
def allow_only(monkeypatch):
    from app.core.config import settings

    def set_domains(value, environment="development"):
        monkeypatch.setattr(settings, "EMAIL_ALLOWED_DOMAINS", value)
        monkeypatch.setattr(settings, "ENVIRONMENT", environment)

    return set_domains


def test_grouped_mail_skips_addresses_outside_the_list(client, db, resend, allow_only, caplog):
    allow_only("manssuetude.com, resend.dev")
    admin = make_user(db, role="admin", email="dev@manssuetude.com")
    tester = make_user(db, role="member", email="delivered@resend.dev")
    others = [make_user(db, role="member") for _ in range(5)]  # @example.com

    with caplog.at_level(logging.INFO):
        response = client.post(GROUPED_ROUTE, json=window_payload(), headers=auth_headers(admin))

    assert response.status_code == 200, response.text
    assert sorted(resend.recipients) == sorted([admin.email, tester.email])
    assert "5 skipped" in caplog.text
    assert not any(o.email in caplog.text for o in others)  # skipped, masked


def test_single_mail_outside_the_list_is_skipped_without_error(db, resend, allow_only, caplog):
    from app.services.email_service import ResendEmailService

    allow_only("manssuetude.com")
    with caplog.at_level(logging.INFO):
        ok = ResendEmailService().send_otp_email("toto.durand@example.com", "Toto Durand", "123456")

    assert ok is True  # the caller goes on as if the mail had left
    assert resend.calls == []
    assert "Email skipped (EMAIL_ALLOWED_DOMAINS)" in caplog.text
    assert "toto.durand@example.com" not in caplog.text


def test_single_mail_inside_the_list_is_sent(db, resend, allow_only):
    from app.services.email_service import ResendEmailService

    allow_only("manssuetude.com,resend.dev")
    assert ResendEmailService().send_otp_email("dev@Manssuetude.com", "Dev", "123456") is True
    assert resend.recipients == ["dev@Manssuetude.com"]


def test_a_subdomain_is_not_in_the_list(db, resend, allow_only):
    from app.core.email_allowlist import is_allowed_recipient

    allow_only("manssuetude.com")
    assert is_allowed_recipient("dev@manssuetude.com")
    assert not is_allowed_recipient("dev@mail.manssuetude.com")
    assert not is_allowed_recipient("dev@manssuetude.com.example.org")


@pytest.mark.parametrize("environment", ["production", "Production"])
def test_production_ignores_the_variable(db, resend, allow_only, environment):
    from app.core.email_allowlist import allowed_domains
    from app.services.email_service import ResendEmailService

    allow_only("manssuetude.com", environment=environment)
    assert allowed_domains() is None
    assert ResendEmailService().send_otp_email("toto.durand@example.com", "Toto", "123456") is True
    users = [make_user(db, role="member") for _ in range(3)]
    result = BulkEmailService().send_to_each(
        "test",
        users,
        lambda mail, user: mail.send_theme_poll_created_email(
            to_email=user.email, to_name="T", poll_title="T", poll_question="Q"
        ),
    )
    assert (result.sent, result.skipped) == (3, 0)
    assert len(resend.recipients) == 4


def test_unset_variable_sends_to_everyone(db, resend, allow_only):
    from app.core.email_allowlist import allowed_domains

    allow_only("")
    assert allowed_domains() is None
    allow_only(" , ")
    assert allowed_domains() is None
