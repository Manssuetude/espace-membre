from app.database import Base

# Import all models so Alembic can detect them
from app.models.user import User
from app.models.otp import OTP
from app.models.revoked_token import RevokedToken
from app.models.audit_log import AuditLog
from app.models.attendance import AttendanceScanSession, Attendance
from app.models.absence_alert import AbsenceAlert
from app.models.guest_decision import GuestDecision
from app.models.guest_limit_alert import GuestLimitAlert
from app.models.email_template import EmailTemplate, EmailTemplateAttachment
from app.models.form_acceptance import FormAcceptance
from app.models.notification import Notification, NotificationPreference
from app.models.news_post import NewsPost
from app.models.resource_view import ResourceView
from app.models.commission_page import CommissionWork, CommissionMedia
from app.models.governance import OfficeHolder, GovernanceDocument
from app.models.theme import Theme, ThemeProposalWindow
from app.models.location import Location
from app.models.session import Session, SessionObjective, SessionRegistration
from app.models.work_group import WorkGroup, WorkGroupMember
from app.models.resource import Resource
from app.models.poll import Poll, PollQuestion, PollOption, PollVote
from app.models.feedback import Feedback
from app.models.session_invite import SessionInvite
from app.models.invitation_request import InvitationRequest
from app.models.activity_template import ActivityTemplate
from app.models.commission import Commission, CommissionMember, CommissionApplication
from app.models.library import (
    Book,
    BookRequest,
    BookLoan,
    BookWishlistItem,
    BookNotification,
)
from app.models.award import (
    AwardCategory,
    AwardNomination,
    AwardCandidate,
    AwardVote,
    AwardWinner,
    AwardSettings,
)
from app.models.user_award import UserAwardWin

__all__ = [
    "Base",
    "User",
    "OTP",
    "Theme",
    "ThemeProposalWindow",
    "Location",
    "Session",
    "SessionObjective",
    "SessionRegistration",
    "WorkGroup",
    "WorkGroupMember",
    "Resource",
    "Poll",
    "PollQuestion",
    "PollOption",
    "PollVote",
    "Feedback",
    "SessionInvite",
    "InvitationRequest",
    "ActivityTemplate",
    "Commission",
    "CommissionMember",
    "CommissionApplication",
    "Book",
    "BookRequest",
    "BookLoan",
    "BookWishlistItem",
    "BookNotification",
    "AwardCategory",
    "AwardNomination",
    "AwardCandidate",
    "AwardVote",
    "AwardWinner",
    "AwardSettings",
    "UserAwardWin",
]
