from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid
from datetime import datetime


class EmailTemplate(Base):
    """An email whose subject and body admins edit instead of it being fixed in the code. A key with no
    row yet uses the default text from email_template_defaults."""

    __tablename__ = "email_templates"

    key = Column(String(50), primary_key=True)
    subject = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class EmailTemplateAttachment(Base):
    """A file (document, image) sent with every mail of a template. The file lives in R2.

    Linked to the template by key only, not by foreign key: an attachment can be added before the
    text of a template was ever edited (a template with no row uses its default text)."""

    __tablename__ = "email_template_attachments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    template_key = Column(String(50), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(100), nullable=False)
    size = Column(Integer, nullable=False)
    file_reference = Column(String(500), nullable=False)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
