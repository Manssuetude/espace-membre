from app.database import Base

# Import all models so Alembic can detect them
from app.models.user import User
from app.models.otp import OTP
from app.models.theme import Theme, ThemeProposalWindow
from app.models.location import Location
from app.models.session import Session, SessionObjective, SessionRegistration
from app.models.work_group import WorkGroup, WorkGroupMember
from app.models.resource import Resource, ResourceRead
from app.models.poll import Poll, PollQuestion, PollOption, PollVote
from app.models.feedback import Feedback
from app.models.session_invite import SessionInvite
from app.models.invitation_request import InvitationRequest
from app.models.activity_template import ActivityTemplate
from app.models.commission import (
    Commission,
    CommissionMember,
    CommissionApplication,
    CommissionPermission,
)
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

# v2 (EM-006)
from app.models.consent import MemberConsent
from app.models.attendance import AttendanceWindow, SessionAttendance
from app.models.guest import GuestDecision, GuestLimitException
from app.models.event import Event, EventRegistration
from app.models.announcement import Announcement, AnnouncementTarget, AnnouncementRead
from app.models.notification import (
    Notification,
    NotificationPreference,
    PushSubscription,
    EmailDailyCounter,
)
from app.models.calendar_feed import CalendarFeed
from app.models.project import (
    Project,
    ProjectMilestone,
    Taskforce,
    TaskforceMember,
    TaskforceTask,
)
from app.models.governance_document import GovernanceDocument
from app.models.member_session import MemberSession

__all__ = [
    "Base",
    "MemberSession",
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
    "CommissionPermission",
    "ResourceRead",
    "MemberConsent",
    "AttendanceWindow",
    "SessionAttendance",
    "GuestDecision",
    "GuestLimitException",
    "Event",
    "EventRegistration",
    "Announcement",
    "AnnouncementTarget",
    "AnnouncementRead",
    "Notification",
    "NotificationPreference",
    "PushSubscription",
    "EmailDailyCounter",
    "CalendarFeed",
    "Project",
    "ProjectMilestone",
    "Taskforce",
    "TaskforceMember",
    "TaskforceTask",
    "GovernanceDocument",
]
