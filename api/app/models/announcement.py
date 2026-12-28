"""Announcements (v2, EM-006): content, targets and anonymous read counts."""
from sqlalchemy import CheckConstraint, Column, Date, DateTime, ForeignKey, PrimaryKeyConstraint, Text, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class Announcement(Base):
    __tablename__ = "announcements"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    title = Column(Text, nullable=False)
    body = Column(Text, nullable=False)
    importance = Column(Text, nullable=False, server_default=text("'normal'"))  # normal, important
    author_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))  # trigger

    __table_args__ = (
        CheckConstraint("importance IN ('normal','important')", name="ck_announcements_importance"),
    )


class AnnouncementTarget(Base):
    """Who an announcement is for. target_id points to a commission or a taskforce
    depending on target_type, so it has no foreign key."""

    __tablename__ = "announcement_targets"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    announcement_id = Column(
        UUID(as_uuid=True), ForeignKey("announcements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_type = Column(Text, nullable=False)  # all, commission, taskforce, guests, late_dues
    target_id = Column(UUID(as_uuid=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "target_type IN ('all','commission','taskforce','guests','late_dues')",
            name="ck_announcement_targets_type",
        ),
        CheckConstraint(
            "target_type NOT IN ('commission','taskforce') OR target_id IS NOT NULL",
            name="ck_announcement_targets_target_id",
        ),
    )


class AnnouncementRead(Base):
    """Unique readers of an announcement. reader_hash is sha256(secret salt + member +
    announcement): readers are counted without knowing who read."""

    __tablename__ = "announcement_reads"

    announcement_id = Column(UUID(as_uuid=True), ForeignKey("announcements.id"), nullable=False)
    reader_hash = Column(Text, nullable=False)
    first_read_at = Column(Date, nullable=False, server_default=text("CURRENT_DATE"))

    __table_args__ = (PrimaryKeyConstraint("announcement_id", "reader_hash"),)
