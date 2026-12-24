"""Session attendance (v2, EM-006): QR check-in windows and recorded attendances."""
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class AttendanceWindow(Base):
    """A check-in window opened during a session. secret is never readable outside
    the API (RLS enabled with no policy)."""

    __tablename__ = "attendance_windows"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id"), nullable=False, index=True)
    secret = Column(Text, nullable=False)
    rotation_seconds = Column(Integer, nullable=False, server_default=text("15"))
    opened_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    opened_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    closes_at = Column(DateTime(timezone=True), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("rotation_seconds > 0", name="ck_attendance_windows_rotation"),
    )


class SessionAttendance(Base):
    """One attendance per member and session. method = qr requires a registration
    (checked by the API)."""

    __tablename__ = "session_attendances"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    method = Column(Text, nullable=False)  # qr, manual, on_site
    window_id = Column(UUID(as_uuid=True), ForeignKey("attendance_windows.id"), nullable=True)
    recorded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    recorded_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("session_id", "user_id", name="uq_session_attendances_session_user"),
        CheckConstraint("method IN ('qr','manual','on_site')", name="ck_session_attendances_method"),
    )
