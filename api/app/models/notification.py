"""Notifications (v2, EM-006): in-app notifications, preferences, web push
subscriptions and the shared daily e-mail counter."""
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base

NOTIFICATION_DOMAINS = (
    "'sessions','events','announcements','commissions','taskforces',"
    "'dues','integration','library','system','polls','awards'"
)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    recipient_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    domain = Column(Text, nullable=False)
    type = Column(Text, nullable=False)
    title = Column(Text, nullable=False)
    body = Column(Text, nullable=True)
    link = Column(Text, nullable=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    email_status = Column(Text, nullable=False, server_default=text("'none'"))
    # COM-013: where the notification is shown, who wrote it, its link in the EB, and its mail
    # (priority 2 to 4 under the daily quota, empty if no mail; not sent after email_expires_at).
    target_app = Column(Text, nullable=False, server_default=text("'em'"))
    source_app = Column(Text, nullable=False, server_default=text("'eb'"))
    link_eb = Column(Text, nullable=True)
    email_priority = Column(SmallInteger, nullable=True)
    email_expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(f"domain IN ({NOTIFICATION_DOMAINS})", name="ck_notifications_domain"),
        CheckConstraint(
            "email_status IN ('none','queued','sent','deferred','failed')",
            name="ck_notifications_email_status",
        ),
        CheckConstraint("target_app IN ('em','eb','both')", name="ck_notifications_target_app"),
        CheckConstraint("source_app IN ('em','eb')", name="ck_notifications_source_app"),
        CheckConstraint("email_priority BETWEEN 2 AND 4", name="ck_notifications_email_priority"),
        Index("ix_notifications_recipient_created", "recipient_id", "created_at"),
    )


class NotificationPreference(Base):
    """Per member and domain. Important announcements and dues reminders cannot be
    turned off (EM-053, enforced by the API)."""

    __tablename__ = "notification_preferences"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    domain = Column(Text, nullable=False)
    in_app = Column(Boolean, nullable=False, server_default=text("true"))
    push = Column(Boolean, nullable=False, server_default=text("true"))
    email = Column(Boolean, nullable=False, server_default=text("false"))

    __table_args__ = (
        PrimaryKeyConstraint("user_id", "domain"),
        CheckConstraint(
            f"domain IN ({NOTIFICATION_DOMAINS})", name="ck_notification_preferences_domain"
        ),
    )


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    app = Column(Text, nullable=False)  # em, eb
    endpoint = Column(Text, nullable=False)
    keys = Column(JSONB, nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("endpoint", name="uq_push_subscriptions_endpoint"),
        CheckConstraint("app IN ('em','eb')", name="ck_push_subscriptions_app"),
    )


class EmailDailyCounter(Base):
    """Shared by the EM and the EB, to stay within the free Resend quota. One row per UTC day;
    written through public.reserve_emails() (daily and monthly ceilings per priority) and
    public.release_emails() (COM-013)."""

    __tablename__ = "email_daily_counters"

    day = Column(Date, primary_key=True)
    sent = Column(Integer, nullable=False, server_default=text("0"))
    received = Column(Integer, nullable=False, server_default=text("0"))

    __table_args__ = (
        CheckConstraint("sent >= 0", name="ck_email_daily_counters_sent"),
        CheckConstraint("received >= 0", name="ck_email_daily_counters_received"),
    )
