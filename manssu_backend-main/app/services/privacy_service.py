"""Personal data rights of a member: export everything held about them, and delete their account by
anonymization (CDC section 11).

Anonymizing, not deleting: the participation history (registrations, attendance, votes) stays so the
association's statistics are not distorted, while everything that identifies the person is erased.

Every column that points at a user is classified in EXPORT_SOURCES (data about the person, exported
and kept) or ACTOR_COLUMNS (the person acted on someone else's data, not exported). A test makes a new
user foreign key fail until it is classified here, so a new table cannot silently escape the export."""
import logging
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (registers every table on the metadata)
import app.models.questionnaire  # noqa: F401  (not re-exported by app.models)
from app.database import Base
from app.models.audit_log import AuditLog
from app.models.invitation_request import InvitationRequest
from app.models.otp import OTP
from app.models.session_invite import SessionInvite
from app.models.user import User
from app.services.audit_service import AuditAction, AuditService
from app.services.email_service import ResendEmailService
from app.services.r2_storage_service import R2StorageService

logger = logging.getLogger(__name__)

ANONYMIZED_LABEL = "anonymized"
# A domain the email validation accepts (".invalid" is rejected) and that can never receive mail
ANONYMIZED_DOMAIN = "anonymized.example.com"
DELETED_STATUS = "deleted"

# Data about the person: table -> the columns that tie a row to them (any of them matches)
EXPORT_SOURCES: Dict[str, List[str]] = {
    "absence_alerts": ["user_id"],
    "attendances": ["user_id"],
    "award_candidates": ["nominated_user_id"],
    "award_nominations": ["nominated_user_id", "proposed_by_user_id"],
    "award_votes": ["voter_user_id"],
    "book_loans": ["borrower_id", "owner_id"],
    "book_notifications": ["user_id"],
    "book_requests": ["requester_id"],
    "book_wishlist_items": ["user_id"],
    "books": ["owner_id"],
    "commission_applications": ["user_id"],
    "commission_members": ["user_id"],
    "commissions": ["leader_id"],
    "feedbacks": ["submitted_by"],
    "form_acceptances": ["user_id"],
    "guest_decisions": ["user_id"],
    "guest_limit_alerts": ["user_id"],
    "invitation_requests": ["requested_by"],
    "notification_preferences": ["user_id"],
    "office_holders": ["user_id"],
    "notifications": ["user_id"],
    "news_posts": ["author_id"],
    "poll_votes": ["user_id"],
    "questionnaire_responses": ["user_id"],
    "resource_views": ["user_id"],
    "resources": ["created_by"],
    "session_invites": ["used_by"],
    "session_registrations": ["user_id"],
    "themes": ["submitted_by"],
    "user_award_wins": ["user_id"],
    "work_group_members": ["user_id"],
}

# The person acted on somebody else's data (or an admin acted on theirs): not exported as theirs
ACTOR_COLUMNS = {
    "absence_alerts.followed_up_by",
    "attendance_scan_sessions.opened_by",
    "attendances.recorded_by",
    "commission_media.uploaded_by",
    "commission_works.created_by",
    "audit_log.actor_id",
    "commission_applications.reviewed_by_id",
    "email_template_attachments.uploaded_by",
    "email_templates.updated_by",
    "governance_documents.uploaded_by",
    "office_holders.updated_by",
    "guest_decisions.decided_by",
    "invitation_requests.reviewed_by",
    "resources.reviewed_by",
    "session_invites.created_by",
    "theme_proposal_windows.created_by",
    "themes.reviewed_by",
}

# Never part of the export: secrets and internal markers
PROFILE_EXCLUDED = {"password_hash", "last_birthday_mail_year", "calendar_token"}


def user_foreign_keys() -> List[str]:
    """Every 'table.column' of the schema that references users.id."""
    found = []
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            if any(fk.column.table.name == "users" for fk in column.foreign_keys):
                found.append(f"{table.name}.{column.name}")
    return found


def unclassified_user_foreign_keys() -> List[str]:
    classified = {f"{t}.{c}" for t, cols in EXPORT_SOURCES.items() for c in cols} | ACTOR_COLUMNS
    return sorted(set(user_foreign_keys()) - classified)


def _json_safe(value):
    if isinstance(value, (uuid.UUID,)):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return None
    return value


class PrivacyService:
    class LastSuperAdmin(Exception):
        """The only active super administrator cannot delete their account."""

    def __init__(self, db: Session):
        self.db = db

    # --- export ---------------------------------------------------------------------------------------

    def export(self, user: User) -> dict:
        """Everything held about the person, as JSON-ready data."""
        profile = {
            column.name: _json_safe(getattr(user, column.name))
            for column in User.__table__.columns
            if column.name not in PROFILE_EXCLUDED
        }
        return {
            "exportedAt": datetime.utcnow().isoformat(),
            "user": profile,
            "data": {table: self._rows(table, columns, user) for table, columns in EXPORT_SOURCES.items()},
        }

    def _rows(self, table_name: str, columns: List[str], user: User) -> List[dict]:
        table = Base.metadata.tables[table_name]
        rows = self.db.execute(select(table).where(or_(*[table.c[c] == user.id for c in columns]))).mappings().all()
        # Other people's ids stay out of the rows: only the columns tying the row to this person are kept
        user_columns = {
            c.name for c in table.columns if any(fk.column.table.name == "users" for fk in c.foreign_keys)
        }
        hidden = user_columns - set(columns)
        return [{k: _json_safe(v) for k, v in row.items() if k not in hidden} for row in rows]

    # --- deletion by anonymization -------------------------------------------------------------------------

    def anonymize(self, user: User) -> None:
        """Erase everything that identifies the person and lock the account. History is kept."""
        if user.role == "super_admin" and self._other_active_super_admins(user) == 0:
            raise self.LastSuperAdmin()

        old_email = user.email
        old_name = f"{user.first_name} {user.last_name}".strip()
        old_avatar = user.avatar_url

        user.email = f"deleted-{user.id}@{ANONYMIZED_DOMAIN}"
        user.first_name, user.last_name = "Ancien", "membre"
        for attribute in (
            "phone", "address", "postal_code", "city", "bio", "avatar_url", "date_of_birth",
            "emergency_contact_name", "emergency_contact_phone", "job_title", "social_links",
            "field_visibility", "password_hash", "calendar_token",
        ):
            setattr(user, attribute, None)
        user.photo_refused = user.video_refused = False
        user.status = DELETED_STATUS

        # Copies of the identity held elsewhere
        self.db.execute(delete(OTP).where(OTP.email == old_email))
        self.db.execute(delete(SessionInvite).where(SessionInvite.email == old_email))
        self.db.execute(
            update(InvitationRequest)
            .where(InvitationRequest.email == old_email)
            .values(email=user.email, full_name="Ancien membre")
        )
        self.db.execute(update(AuditLog).where(AuditLog.actor_id == user.id).values(actor_label=ANONYMIZED_LABEL))
        self.db.execute(
            update(AuditLog)
            .where(AuditLog.target_type == "user", AuditLog.target_id == str(user.id))
            .values(target_label=ANONYMIZED_LABEL)
        )

        AuditService(self.db).record(
            user, AuditAction.USER_ANONYMIZED, "user", str(user.id), target_label=ANONYMIZED_LABEL,
            before=None, after={"status": DELETED_STATUS},
        )
        self.db.commit()

        # After the commit: neither a mail nor a storage failure may undo the erasure
        self._confirm_by_mail(old_email, old_name)
        self._delete_avatar(old_avatar)

    def _other_active_super_admins(self, user: User) -> int:
        return (
            self.db.query(User)
            .filter(User.role == "super_admin", User.status == "active", User.id != user.id)
            .count()
        )

    @staticmethod
    def _confirm_by_mail(email: str, name: str) -> None:
        try:
            ResendEmailService().send_notification_email(
                to_email=email,
                to_name=name,
                subject="Votre compte Manssuétude a été supprimé",
                title="Compte supprimé",
                message=(
                    "Votre compte a bien été supprimé : vos données personnelles ont été effacées. "
                    "Seul l'historique de participation, devenu anonyme, est conservé pour les statistiques de l'association."
                ),
                tags=["account-deleted"],
            )
        except Exception:
            logger.error("Could not send the account deletion confirmation", exc_info=True)

    @staticmethod
    def _delete_avatar(url: Optional[str]) -> None:
        if not url:
            return
        try:
            storage = R2StorageService()
            base = (storage.public_base_url or "").rstrip("/")
            if base and url.startswith(base + "/"):
                storage.delete_file(url[len(base) + 1:])
        except Exception:
            logger.error("Could not delete the stored avatar of an anonymized account", exc_info=True)
