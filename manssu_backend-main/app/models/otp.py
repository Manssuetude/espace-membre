from sqlalchemy import Column, String, Boolean, DateTime, Index, Integer, Text, CheckConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid
from datetime import datetime


class OTP(Base):
    __tablename__ = "otps"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), nullable=False, index=True)
    # v1 plain code. Left empty since EM-007 (only code_hash is written); dropped after the v1 is retired.
    code = Column(String(10), nullable=True, index=True)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    # v2 (EM-006, EM-007): hashed code and brute-force lock. code_hash stays nullable
    # while the v1 may still write plain codes; made NOT NULL after the v1 is retired.
    code_hash = Column(Text, nullable=True)
    attempts = Column(Integer, nullable=False, server_default=text("0"))
    locked_until = Column(DateTime(timezone=True), nullable=True)
    
    # Composite index for email and code lookup
    __table_args__ = (
        Index('idx_otps_email_code', 'email', 'code'),
        CheckConstraint("attempts >= 0", name="ck_otps_attempts"),
    )

