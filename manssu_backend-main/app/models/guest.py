"""Guest follow-up (v2, EM-006): integration decisions and invitation limit exceptions.

The number of invitations left to a guest is computed by the
public.guest_invitation_counts view (limit of 3 + exceptions).
"""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, Text, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class GuestDecision(Base):
    __tablename__ = "guest_decisions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    guest_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    decision = Column(Text, nullable=False)  # accepted, refused
    reason = Column(Text, nullable=True)  # required when refused
    decided_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("decision IN ('accepted','refused')", name="ck_guest_decisions_decision"),
        CheckConstraint(
            "decision <> 'refused' OR nullif(btrim(reason), '') IS NOT NULL",
            name="ck_guest_decisions_refusal_reason",
        ),
    )


class GuestLimitException(Base):
    __tablename__ = "guest_limit_exceptions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    guest_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    extra_invitations = Column(Integer, nullable=False, server_default=text("1"))
    reason = Column(Text, nullable=False)
    granted_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("extra_invitations > 0", name="ck_guest_limit_exceptions_extra"),
    )
