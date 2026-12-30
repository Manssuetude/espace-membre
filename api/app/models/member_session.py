"""Login sessions of the Espace Membre (EM-008), on the model of bureau.login_sessions.

One row per device: each successful login (verify-otp, register-guest) opens a session,
and its id goes in the JWT as the claim "sid". The JWT is refused once its session is
revoked (logout, suspension), past expires_at (the JWT expiry) or idle for too long.
No token is stored: the JWT is signed, so a session id alone gives no access.
"""
import uuid

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


TABLE_COMMENT = "Sessions de connexion de l'Espace Membre, une par appareil (EM-008). Le JWT porte l'id (claim sid). Écrite par : EM."


class MemberSession(Base):
    __tablename__ = "member_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    last_seen_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    # Kept up to date by the trigger public.set_updated_at() (migration).
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="ck_member_sessions_expires_after_created"),
        Index("ix_member_sessions_user_id", "user_id"),
        Index("ix_member_sessions_active_user", "user_id", postgresql_where=text("revoked_at IS NULL")),
        Index("ix_member_sessions_expires_at", "expires_at"),
        {"comment": TABLE_COMMENT},
    )
