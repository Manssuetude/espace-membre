from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid
from datetime import datetime


class AttendanceScanSession(Base):
    """A QR scan window opened for one séance. A new code is generated at every opening, and the
    window closes by itself one hour after it opened (checked at each scan, no scheduled job)."""

    __tablename__ = "attendance_scan_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    code = Column(String(64), nullable=False, unique=True, index=True)
    opened_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)
    opened_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class Attendance(Base):
    """Dated presence history: one row per person and séance, kept after corrections.
    `present` is False when an admin corrected a presence to an absence."""

    __tablename__ = "attendances"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    present = Column(Boolean, nullable=False, default=True, server_default="true")
    method = Column(String(10), nullable=False)  # qr | manual
    recorded_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    recorded_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    __table_args__ = (Index("idx_attendances_session_user", "session_id", "user_id", unique=True),)
