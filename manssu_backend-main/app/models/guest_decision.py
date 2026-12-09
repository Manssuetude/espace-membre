from sqlalchemy import Column, DateTime, ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid


class GuestDecision(Base):
    """The Integration commission's decision on a guest: validated (they became a member) or
    refused. A guest invited again later can get a new decision; the latest one wins."""

    __tablename__ = "guest_decisions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    decision = Column(String(10), nullable=False)  # validated | refused
    decided_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # Database clock, which advances between rows of one transaction (see AuditLog.created_at)
    decided_at = Column(DateTime, nullable=False, server_default=text("timezone('utc', clock_timestamp())"))
    reason = Column(Text, nullable=True)
