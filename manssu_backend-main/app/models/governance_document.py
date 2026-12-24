"""Governance documents (v2, EM-006): minutes of Bureau meetings and general
assemblies, published to members as Drive links."""
from sqlalchemy import CheckConstraint, Column, Date, DateTime, ForeignKey, Text, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class GovernanceDocument(Base):
    __tablename__ = "governance_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    title = Column(Text, nullable=False)
    doc_type = Column(Text, nullable=False)  # bureau_minutes, ag_minutes
    doc_date = Column(Date, nullable=False)
    drive_url = Column(Text, nullable=False)
    published_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "doc_type IN ('bureau_minutes','ag_minutes')", name="ck_governance_documents_type"
        ),
    )
