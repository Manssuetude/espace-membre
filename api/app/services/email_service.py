"""
Transactional mails sent through the Resend API.

Entry point kept for the callers (EM-086): the code is in app/services/email/, one module
for the sending (sender.py), one for the common template (templates.py) and one mixin per
domain. Grouped mails go through app/services/bulk_email_service.py.
"""
from app.services.email.account import AccountEmails
from app.services.email.auth import AuthEmails
from app.services.email.awards import AwardEmails
from app.services.email.commissions import CommissionEmails
from app.services.email.feedback_questionnaires import FeedbackQuestionnaireEmails
from app.services.email.library import LibraryEmails
from app.services.email.sender import EmailSender, strip_tags
from app.services.email.sessions import SessionEmails
from app.services.email.templates import NotificationTemplate
from app.services.email.themes_polls import ThemePollEmails

__all__ = ["EmailService", "ResendEmailService", "strip_tags"]


class ResendEmailService(
    AuthEmails,
    SessionEmails,
    FeedbackQuestionnaireEmails,
    ThemePollEmails,
    AwardEmails,
    LibraryEmails,
    AccountEmails,
    CommissionEmails,
    NotificationTemplate,
    EmailSender,
):
    """Every transactional mail of the EM, sent one by one through Resend."""


EmailService = ResendEmailService
