"""Personal calendar feeds (v2, EM-006). Only the hash of the token is stored;
one active link per member."""
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class CalendarFeed(Base):
    __tablename__ = "calendar_feeds"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    token_hash = Column(Text, nullable=False)
    include_sessions = Column(Boolean, nullable=False, server_default=text("true"))
    include_events = Column(Boolean, nullable=False, server_default=text("true"))
    include_commission = Column(Boolean, nullable=False, server_default=text("true"))
    include_taskforce = Column(Boolean, nullable=False, server_default=text("true"))
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_calendar_feeds_token_hash"),
        Index(
            "uq_calendar_feeds_active_user", "user_id",
            unique=True, postgresql_where=text("revoked_at IS NULL"),
        ),
    )
