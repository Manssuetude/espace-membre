"""Association events (v2, EM-006), distinct from the sessions."""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, Text, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class Event(Base):
    __tablename__ = "events"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    title = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    kind = Column(Text, nullable=False)  # internal, external
    status = Column(Text, nullable=False, server_default=text("'draft'"))  # draft, published, done, cancelled
    starts_at = Column(DateTime(timezone=True), nullable=False, index=True)
    ends_at = Column(DateTime(timezone=True), nullable=True)
    location_id = Column(UUID(as_uuid=True), ForeignKey("locations.id"), nullable=True)
    location_text = Column(Text, nullable=True)
    ticket_url = Column(Text, nullable=True)
    photos_url = Column(Text, nullable=True)
    max_participants = Column(Integer, nullable=True)
    organizer_commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))  # trigger
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)

    __table_args__ = (
        CheckConstraint("kind IN ('internal','external')", name="ck_events_kind"),
        CheckConstraint(
            "status IN ('draft','published','done','cancelled')", name="ck_events_status"
        ),
        CheckConstraint("max_participants > 0", name="ck_events_max_participants"),
    )


class EventRegistration(Base):
    """Members only (checked by the API). A cancelled registration is kept."""

    __tablename__ = "event_registrations"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    event_id = Column(UUID(as_uuid=True), ForeignKey("events.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    registered_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    cancelled_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index(
            "uq_event_registrations_active", "event_id", "user_id",
            unique=True, postgresql_where=text("cancelled_at IS NULL"),
        ),
    )
