from sqlalchemy import Column, String, Integer, Text, Date, DateTime, ForeignKey, Index, CheckConstraint, PrimaryKeyConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base
import uuid
from datetime import datetime


class Resource(Base):
    __tablename__ = "resources"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    type = Column(String(20), nullable=False, index=True)  # file, video, audio, folder
    link = Column(String(500), nullable=False)
    folder_description = Column(Text, nullable=True)
    category = Column(String(100), nullable=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    file_path = Column(String(500), nullable=True)  # For uploaded files
    file_size = Column(Integer, nullable=True)  # In bytes
    status = Column(String(20), nullable=False, default="pending", index=True)  # pending, approved, rejected
    reviewed_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_notes = Column(Text, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    kind = Column(Text, nullable=False, server_default=text("'session_resource'"))  # session_resource, minutes (v2)
    
    # Relationships
    session = relationship("Session", back_populates="resources")
    creator = relationship("User", back_populates="created_resources", foreign_keys=[created_by])
    reviewer = relationship("User", foreign_keys=[reviewed_by])

    __table_args__ = (
        CheckConstraint("kind IN ('session_resource','minutes')", name="ck_resources_kind"),
    )


class ResourceRead(Base):
    """Unique readers of a resource (v2, EM-006). reader_hash is sha256(secret salt +
    member + resource): readers are counted without knowing who read."""
    __tablename__ = "resource_reads"

    resource_id = Column(UUID(as_uuid=True), ForeignKey("resources.id"), nullable=False)
    reader_hash = Column(Text, nullable=False)
    first_read_at = Column(Date, nullable=False, server_default=text("CURRENT_DATE"))
    opens = Column(Integer, nullable=False, server_default=text("1"))

    __table_args__ = (
        PrimaryKeyConstraint("resource_id", "reader_hash"),
        CheckConstraint("opens >= 1", name="ck_resource_reads_opens"),
    )

