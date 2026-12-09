from sqlalchemy import Column, String, DateTime
from app.database import Base
from datetime import datetime


class RevokedToken(Base):
    """A JWT that was logged out before its expiry. Rows can be purged once expires_at has passed."""

    __tablename__ = "revoked_tokens"

    jti = Column(String(64), primary_key=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    revoked_at = Column(DateTime, nullable=False, default=datetime.utcnow)
