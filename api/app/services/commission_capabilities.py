"""Capabilities given by the Bureau to a commission (public.commission_permissions, EB-010).

A right in the EM never depends on the name of a commission: it comes from a capability
not revoked, held by an active commission whose member (left_at empty) or leader is the
user. Values: publish_session_resources, publish_minutes, manage_session_plan, manage_awards.
"""
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.commission import Commission, CommissionMember, CommissionPermission
from app.models.user import User


def has_commission_capability(db: Session, user: User, capability: str) -> bool:
    """True when the user is a current member or the leader of an active commission that
    holds this capability, not revoked. No admin shortcut: callers decide."""
    current_member = (
        db.query(CommissionMember.id)
        .filter(
            CommissionMember.commission_id == Commission.id,
            CommissionMember.user_id == user.id,
            CommissionMember.left_at.is_(None),
        )
        .exists()
    )
    return (
        db.query(Commission.id)
        .join(CommissionPermission, CommissionPermission.commission_id == Commission.id)
        .filter(
            Commission.status == "active",
            CommissionPermission.capability == capability,
            CommissionPermission.revoked_at.is_(None),
            or_(Commission.leader_id == user.id, current_member),
        )
        .first()
        is not None
    )
