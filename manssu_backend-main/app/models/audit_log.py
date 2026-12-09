from sqlalchemy import Column, DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from app.database import Base
import uuid


class AuditLog(Base):
    """One sensitive admin action: who did what, to whom, when, with the values before and after.

    Append only. The actor and the target are also stored as plain text snapshots so an entry
    stays readable after the account it points to is deleted."""

    __tablename__ = "audit_log"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_label = Column(String(255), nullable=False)
    action = Column(String(50), nullable=False, index=True)
    target_type = Column(String(30), nullable=False)
    target_id = Column(String(64), nullable=False)
    target_label = Column(String(255), nullable=True)
    before = Column(JSONB, nullable=True)
    after = Column(JSONB, nullable=True)
    # Stamped by the database with clock_timestamp(), which moves forward between two rows of the
    # same transaction (now() and Python clocks can tie), so newest first is a stable order.
    created_at = Column(DateTime, nullable=False, server_default=text("timezone('utc', clock_timestamp())"), index=True)

    __table_args__ = (Index("idx_audit_log_target", "target_type", "target_id"),)
