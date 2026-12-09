from sqlalchemy import Column, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid
from datetime import datetime


class GuestLimitAlert(Base):
    """Remembers which alert was already sent about which guest, so the daily job mails each
    level (approaching, reached) once."""

    __tablename__ = "guest_limit_alerts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    level = Column(String(20), nullable=False)  # approaching | reached
    sent_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (Index("idx_guest_limit_alerts_level", "user_id", "level", unique=True),)
