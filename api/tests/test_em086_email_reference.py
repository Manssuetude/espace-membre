"""EM-086: every mail sends exactly the same message to Resend before and after the split.

tests/fixtures/em086_email_reference.json was written from the code before EM-086 (one
Resend message per case below: from, to, subject, html, text). The test sends each case
again with the fake Resend of conftest.py and compares. Regenerate the file only for an
intended change of a mail:  python -m tests.test_em086_email_reference
"""
import json
from pathlib import Path

import pytest

from app.core.config import settings

REFERENCE = Path(__file__).parent / "fixtures" / "em086_email_reference.json"
TO = {"to_email": "toto@example.com", "to_name": "Toto Exemple"}

CASES = {
    "otp": ("send_otp_email", {"otp_code": "123456"}),
    "rating_reminder": ("send_session_rating_reminder_email", {"session_title": "La liberté", "session_date": "12/01/2027", "session_id": "s-1"}),
    "rating_reminder_no_date": ("send_session_rating_reminder_email", {"session_title": "La liberté", "session_date": None, "session_id": "s-1"}),
    "feedback": ("send_feedback_created_email", {"subject_line": "Une idée", "category": "suggestion", "feedback_type": "idea", "rating": 4}),
    "feedback_no_rating": ("send_feedback_created_email", {"subject_line": "Une idée", "category": "suggestion", "feedback_type": "idea", "rating": None}),
    "questionnaire": ("send_questionnaire_published_email", {"questionnaire_title": "Bilan", "end_date": "31/01/2027"}),
    "questionnaire_no_end": ("send_questionnaire_published_email", {"questionnaire_title": "Bilan", "end_date": None}),
    "theme_window_opened": ("send_theme_window_opened_email", {"end_date": "15/01/2027"}),
    "theme_window_closed": ("send_theme_window_closed_email", {}),
    "theme_poll": ("send_theme_poll_created_email", {"poll_title": "Vote", "poll_question": "Quel thème ?"}),
    "poll_created": ("send_poll_created_email", {"poll_title": "Sondage", "poll_question": "Quelle date ?", "end_date": "20/01/2027"}),
    "poll_reminder": ("send_poll_reminder_email", {"poll_title": "Sondage", "poll_question": "Quelle date ?", "end_date": "20/01/2027"}),
    "award_teasing": ("send_award_teasing_started_email", {"test_mode": False, "test_note": None}),
    "award_teasing_test": ("send_award_teasing_started_email", {"test_mode": True, "test_note": "Essai"}),
    "award_nominations": ("send_award_nominations_open_email", {"nomination_end_date": "10/02/2027", "test_mode": False, "test_note": None}),
    "award_nominations_test": ("send_award_nominations_open_email", {"nomination_end_date": "10/02/2027", "test_mode": True, "test_note": "Essai"}),
    "award_vote": ("send_award_vote_open_email", {"vote_end_date": "20/02/2027", "test_mode": False, "test_note": None}),
    "award_vote_test": ("send_award_vote_open_email", {"vote_end_date": "20/02/2027", "test_mode": True, "test_note": "Essai"}),
    "award_vote_reminder": ("send_award_vote_reminder_email", {"vote_end_date": "20/02/2027", "test_mode": False, "test_note": None}),
    "award_vote_reminder_test": ("send_award_vote_reminder_email", {"vote_end_date": "20/02/2027", "test_mode": True, "test_note": "Essai"}),
    "award_results": ("send_award_results_published_email", {"test_mode": False, "test_note": None}),
    "award_results_test": ("send_award_results_published_email", {"test_mode": True, "test_note": "Essai"}),
    "library_queue_offer": ("send_library_queue_offer_email", {"book_title": "Le Banquet", "offer_expires_at": "05/01/2027 18:00"}),
    "library_wishlist_match": ("send_library_wishlist_match_email", {"book_title": "Le Banquet", "book_author": "Platon"}),
    "library_wishlist_match_no_author": ("send_library_wishlist_match_email", {"book_title": "Le Banquet", "book_author": None}),
    "library_due_reminder": ("send_library_loan_due_reminder_email", {"book_title": "Le Banquet", "due_at": "06/01/2027"}),
    "library_loan_borrower": ("send_library_loan_created_email", {"book_title": "Le Banquet", "due_at": "06/01/2027", "role": "borrower"}),
    "library_loan_owner": ("send_library_loan_created_email", {"book_title": "Le Banquet", "due_at": "06/01/2027", "role": "owner"}),
    "library_owner_request": ("send_library_owner_request_ready_email", {"book_title": "Le Banquet", "requester_name": "Titi Exemple"}),
    "welcome": ("send_welcome_email", {"temporary_password": None}),
    "welcome_password": ("send_welcome_email", {"temporary_password": "provisoire"}),
    "guest_promoted": ("send_guest_promoted_to_member_email", {}),
    "email_changed": ("send_email_changed_notification", {"old_email": "ancien@example.com", "new_email": "toto@example.com"}),
    "account_suspended": ("send_account_suspended_email", {}),
    "account_unsuspended": ("send_account_unsuspended_email", {}),
    "commission_application": ("send_commission_application_created_email", {"applicant_name": "Titi Exemple", "commission_name": "Communication", "commission_id": "c-1"}),
}


def _fixed_settings(monkeypatch):
    for key, value in {
        "RESEND_API_KEY": "re_test_not_a_real_key",
        "RESEND_FROM_EMAIL": "noreply@example.com",
        "RESEND_FROM_NAME": "Manssuétude",
        "FRONTEND_BASE_URL": "https://membres.example.com",
    }.items():
        monkeypatch.setattr(settings, key, value)


def _messages(resend):
    from app.services.email_service import ResendEmailService

    service = ResendEmailService()
    out = {}
    for case, (method, kwargs) in CASES.items():
        before = len(resend.calls)
        assert getattr(service, method)(**TO, **kwargs) is True, case
        assert len(resend.calls) == before + 1, case
        out[case] = resend.calls[-1]["json"]
    return out


def test_every_mail_sends_the_reference_message(monkeypatch, resend):
    _fixed_settings(monkeypatch)
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    sent = _messages(resend)
    assert sorted(sent) == sorted(reference)
    for case in CASES:
        assert sent[case] == reference[case], case


def test_every_send_method_has_a_case():
    from app.services.email_service import ResendEmailService

    methods = {name for name in dir(ResendEmailService) if name.startswith("send_")}
    assert methods == {method for method, _ in CASES.values()}


if __name__ == "__main__":  # regenerate the reference (intended change of a mail only)
    from tests.conftest import FakeResend

    mp = pytest.MonkeyPatch()
    import requests

    fake = FakeResend()
    mp.setattr(requests, "post", fake.post)
    _fixed_settings(mp)
    REFERENCE.write_text(json.dumps(_messages(fake), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    mp.undo()
    print(f"written: {REFERENCE}")
