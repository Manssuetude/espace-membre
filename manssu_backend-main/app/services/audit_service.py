from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.audit_log import AuditLogEntry
from app.schemas.common import PaginatedResponse

SYSTEM_ACTOR = "system"


class AuditAction:
    """Stable action names stored in the log. New sensitive actions are added here."""

    USER_CREATED = "user.created"
    USER_UPDATED = "user.updated"
    USER_SUSPENDED = "user.suspended"
    USER_REACTIVATED = "user.reactivated"
    USER_PROMOTED = "user.promoted_to_member"
    USER_DELETED = "user.deleted"
    USER_REMOVED = "user.removed"
    USER_ANONYMIZED = "user.anonymized"
    GOVERNANCE_OFFICE_SET = "governance.office_set"
    GOVERNANCE_DOCUMENT_ADDED = "governance.document_added"
    GOVERNANCE_DOCUMENT_REMOVED = "governance.document_removed"
    GUEST_REFUSED = "guest.refused"
    USER_MEMBERSHIP_CONFIRMED = "user.membership_confirmed"
    EMAIL_TEMPLATE_UPDATED = "email_template.updated"
    EMAIL_TEMPLATE_RESET = "email_template.reset"
    EMAIL_TEMPLATE_ATTACHMENT_ADDED = "email_template.attachment_added"
    EMAIL_TEMPLATE_ATTACHMENT_REMOVED = "email_template.attachment_removed"
    ATTENDANCE_SCAN_OPENED = "attendance.scan_opened"
    ATTENDANCE_SCAN_CLOSED = "attendance.scan_closed"
    ATTENDANCE_SET = "attendance.set"
    ATTENDANCE_ALERT_FOLLOWED_UP = "attendance.alert_followed_up"


class AuditService:
    def __init__(self, db: Session):
        self.db = db

    def record(
        self,
        actor: Optional[User],
        action: str,
        target_type: str,
        target_id: str,
        *,
        target_label: Optional[str] = None,
        before: Optional[Dict[str, Any]] = None,
        after: Optional[Dict[str, Any]] = None,
    ) -> AuditLog:
        """Stage an entry in the caller's transaction.

        It is deliberately not committed here: the calling service commits the action and its
        trace together, so a trace is never written for an action that failed and an action is
        never committed without its trace. actor=None means the system itself (scheduled jobs)."""
        entry = AuditLog(
            actor_id=actor.id if actor else None,
            actor_label=actor.email if actor else SYSTEM_ACTOR,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            target_label=target_label,
            before=before,
            after=after,
        )
        self.db.add(entry)
        return entry

    def list_entries(
        self,
        *,
        target_id: Optional[str] = None,
        action: Optional[str] = None,
        actor_id: Optional[str] = None,
        page: int = 1,
        limit: int = 20,
    ) -> PaginatedResponse[AuditLogEntry]:
        query = self.db.query(AuditLog)
        if target_id:
            query = query.filter(AuditLog.target_id == target_id)
        if action:
            query = query.filter(AuditLog.action == action)
        if actor_id:
            query = query.filter(AuditLog.actor_id == actor_id)

        total = query.count()
        rows = (
            query.order_by(AuditLog.created_at.desc(), AuditLog.id)
            .offset((page - 1) * limit)
            .limit(limit)
            .all()
        )
        return PaginatedResponse(
            data=[self._to_entry(row) for row in rows],
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit,
        )

    @staticmethod
    def _to_entry(row: AuditLog) -> AuditLogEntry:
        return AuditLogEntry(
            id=str(row.id),
            action=row.action,
            actorId=str(row.actor_id) if row.actor_id else None,
            actorLabel=row.actor_label,
            targetType=row.target_type,
            targetId=row.target_id,
            targetLabel=row.target_label,
            before=row.before,
            after=row.after,
            createdAt=row.created_at.isoformat(),
        )
