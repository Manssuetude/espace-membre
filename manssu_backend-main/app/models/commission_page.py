from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid
from datetime import datetime


class CommissionWork(Base):
    """An ongoing piece of work of a commission, shown on its page (a commission works all year, unlike
    the work groups which belong to one séance)."""

    __tablename__ = "commission_works"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="planned")  # planned | in_progress | done
    due_date = Column(Date, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class CommissionMedia(Base):
    """A picture, a PDF or a link shown on the commission page. Files live in R2."""

    __tablename__ = "commission_media"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(10), nullable=False)  # image | document | link
    title = Column(String(150), nullable=False)
    file_reference = Column(String(500), nullable=True)  # R2 key, for image and document
    url = Column(String(500), nullable=True)  # for link
    content_type = Column(String(100), nullable=True)
    size = Column(Integer, nullable=True)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
