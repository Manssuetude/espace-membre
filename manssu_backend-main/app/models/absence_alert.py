from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid
from datetime import datetime


class AbsenceAlert(Base):
    """Raised when a member misses several séances in a row (see AbsenceAlertService).

    One alert per streak: `streak_key` is the séance of the member's last presence ("never" when
    they have none), so the same run of absences never raises twice, and coming back then
    disappearing again starts a new alert. The follow-up fields tell whether an admin got back
    in touch with the person."""

    __tablename__ = "absence_alerts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    streak_key = Column(String(64), nullable=False)
    consecutive_absences = Column(Integer, nullable=False)
    last_session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    followed_up = Column(Boolean, nullable=False, default=False, server_default="false", index=True)
    followed_up_at = Column(DateTime, nullable=True)
    followed_up_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    follow_up_note = Column(Text, nullable=True)

    __table_args__ = (Index("idx_absence_alerts_streak", "user_id", "streak_key", unique=True),)
