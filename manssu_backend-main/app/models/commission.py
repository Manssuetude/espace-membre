from sqlalchemy import Column, String, Integer, Text, DateTime, ForeignKey, Index, CheckConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base
import uuid
from datetime import datetime


class Commission(Base):
    """
    Commission model - represents a group with a specific responsibility
    (e.g., communication, resources, IT, etc.)
    """
    __tablename__ = "commissions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    max_members = Column(Integer, nullable=True)  # NULL means unlimited
    leader_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(20), nullable=False, default="active")  # active, archived
    kind = Column(Text, nullable=False, server_default=text("'commission'"))  # commission, bureau (v2)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    leader = relationship("User", foreign_keys=[leader_id], backref="led_commissions")
    members = relationship("CommissionMember", back_populates="commission", cascade="all, delete-orphan")
    applications = relationship("CommissionApplication", back_populates="commission", cascade="all, delete-orphan")

    __table_args__ = (
        Index('idx_commissions_leader', 'leader_id'),
        Index('idx_commissions_status', 'status'),
        CheckConstraint("kind IN ('commission','bureau')", name="ck_commissions_kind"),
        Index('uq_commissions_single_bureau', 'kind', unique=True, postgresql_where=text("kind = 'bureau'")),
    )


class CommissionMember(Base):
    """
    Commission membership - tracks users who are members of a commission
    """
    __tablename__ = "commission_members"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    joined_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    # v2 (EM-006): role inside the commission, and history instead of deletion.
    role = Column(Text, nullable=False, server_default=text("'member'"))  # leader, vice, member
    left_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    commission = relationship("Commission", back_populates="members")
    user = relationship("User", backref="commission_memberships")
    
    # One active membership per user per commission, one active leader and one
    # active vice per commission. Former memberships (left_at set) are kept.
    __table_args__ = (
        Index('idx_commission_members_commission', 'commission_id'),
        Index('idx_commission_members_user', 'user_id'),
        Index(
            'uq_commission_members_active', 'commission_id', 'user_id',
            unique=True, postgresql_where=text("left_at IS NULL"),
        ),
        Index(
            'uq_commission_members_active_role', 'commission_id', 'role',
            unique=True, postgresql_where=text("role IN ('leader','vice') AND left_at IS NULL"),
        ),
        CheckConstraint("role IN ('leader','vice','member')", name="ck_commission_members_role"),
    )


class CommissionApplication(Base):
    """
    Commission application - tracks user applications to join a commission
    """
    __tablename__ = "commission_applications"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="pending")  # pending, approved, rejected
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    reviewed_at = Column(DateTime, nullable=True)
    reviewed_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    rejection_reason = Column(Text, nullable=True)
    
    # Relationships
    commission = relationship("Commission", back_populates="applications")
    user = relationship("User", foreign_keys=[user_id], backref="commission_applications")
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_id])
    
    # Index for quick lookup of pending applications
    __table_args__ = (
        Index('idx_commission_applications_commission', 'commission_id'),
        Index('idx_commission_applications_user', 'user_id'),
        Index('idx_commission_applications_pending', 'commission_id', 'status'),
    )


class CommissionPermission(Base):
    """Capability granted to a commission by the Bureau (v2, EM-006)."""
    __tablename__ = "commission_permissions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id"), nullable=False, index=True)
    capability = Column(Text, nullable=False)  # publish_session_resources, publish_minutes
    granted_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "capability IN ('publish_session_resources','publish_minutes')",
            name="ck_commission_permissions_capability",
        ),
    )
