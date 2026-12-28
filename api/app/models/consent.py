"""Member consents (v2, EM-006).

History is kept: the current choice of a member is the latest row per consent
type, exposed by the public.member_current_consents view.
"""
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Text, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class MemberConsent(Base):
    __tablename__ = "member_consents"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    consent_type = Column(Text, nullable=False)  # image_rights, terms_privacy
    granted = Column(Boolean, nullable=False)
    text_version = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "consent_type IN ('image_rights','terms_privacy')", name="ck_member_consents_type"
        ),
    )
