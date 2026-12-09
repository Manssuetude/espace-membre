from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid
from datetime import datetime


class OfficeHolder(Base):
    """Who holds an office of the Bureau (president, vice president, secretary, treasurer)."""

    __tablename__ = "office_holders"

    office = Column(String(30), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    since = Column(Date, nullable=True)
    updated_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class GovernanceDocument(Base):
    """A governance document: minutes of a Bureau meeting or of a general assembly (PDF in R2)."""

    __tablename__ = "governance_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind = Column(String(30), nullable=False, index=True)  # bureau_minutes | general_assembly
    title = Column(String(150), nullable=False)
    document_date = Column(Date, nullable=False)
    file_reference = Column(String(500), nullable=False)
    size = Column(Integer, nullable=False)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
