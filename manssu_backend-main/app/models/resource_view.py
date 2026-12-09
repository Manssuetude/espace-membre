from sqlalchemy import Column, DateTime, ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import uuid


class ResourceView(Base):
    """One opening of a resource by a member, for the admins' opening statistics."""

    __tablename__ = "resource_views"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    resource_id = Column(UUID(as_uuid=True), ForeignKey("resources.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    opened_at = Column(DateTime, nullable=False, server_default=text("timezone('utc', clock_timestamp())"))

    __table_args__ = (
        Index("idx_resource_views_resource", "resource_id", "opened_at"),
        Index("idx_resource_views_user", "user_id", "opened_at"),
    )
