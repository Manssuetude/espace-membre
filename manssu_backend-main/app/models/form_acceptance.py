from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid


class FormAcceptance(Base):
    """A member accepted a required form (see app.core.required_forms) at a given version. One row
    per version, so a new version asks again while the earlier acceptances stay as history."""

    __tablename__ = "form_acceptances"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    form_key = Column(String(50), nullable=False)
    version = Column(Integer, nullable=False)
    accepted_at = Column(DateTime, nullable=False, server_default=text("timezone('utc', clock_timestamp())"))

    __table_args__ = (Index("idx_form_acceptances_unique", "user_id", "form_key", "version", unique=True),)
