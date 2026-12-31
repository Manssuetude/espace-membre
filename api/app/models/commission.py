from sqlalchemy import Boolean, Column, String, Integer, SmallInteger, Text, DateTime, ForeignKey, Index, CheckConstraint, and_, text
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
    # Kept for an EB migration that still reads it, dropped after the release (EB-116). Never read
    # nor written by the EM: the leaders are the active rows of commission_members with role leader.
    leader_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(20), nullable=False, default="active")  # active, archived
    kind = Column(Text, nullable=False, server_default=text("'commission'"))  # commission, bureau (v2)
    # EB-010, written by the EB. Not returned by the API of the EM yet (EM-015): the
    # WhatsApp link must not reach non-members.
    applications_open = Column(Boolean, nullable=False, server_default=text("true"))
    whatsapp_url = Column(Text, nullable=True)
    drive_url = Column(Text, nullable=True)
    google_group_email = Column(Text, nullable=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    archived_by = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL", name="fk_commissions_archived_by"),
        nullable=True,
    )
    archive_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    # Every row, history included. Owns the rows (cascade): never filter it.
    members = relationship("CommissionMember", back_populates="commission", cascade="all, delete-orphan")
    # Current members only (left_at empty, EB-010). Read-only: no cascade, so a former
    # member's row is never deleted because it is filtered out here.
    active_members = relationship(
        "CommissionMember",
        primaryjoin=lambda: and_(
            CommissionMember.commission_id == Commission.id,
            CommissionMember.left_at.is_(None),
        ),
        viewonly=True,
    )
    applications = relationship("CommissionApplication", back_populates="commission", cascade="all, delete-orphan")

    @property
    def leaders(self):
        """The active leaders (up to two, EB-116), seat 1 first. Needs active_members loaded."""
        rows = [m for m in self.active_members if m.role == "leader"]
        return sorted(rows, key=lambda m: (m.lead_seat or 1, m.joined_at or datetime.min))

    __table_args__ = (
        Index('idx_commissions_leader', 'leader_id'),
        Index('idx_commissions_status', 'status'),
        CheckConstraint("kind IN ('commission','bureau')", name="ck_commissions_kind"),
        Index('uq_commissions_single_bureau', 'kind', unique=True, postgresql_where=text("kind = 'bureau'")),
        CheckConstraint(
            "archived_at IS NOT NULL OR (archived_by IS NULL AND archive_reason IS NULL)",
            name="ck_commissions_archive_fields",
        ),
        CheckConstraint(
            "archive_reason IS NULL OR btrim(archive_reason) <> ''",
            name="ck_commissions_archive_reason_not_blank",
        ),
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
    # EB-116: seat of a leader (1 or 2), so that a commission has two active leaders. Empty for
    # vice and member; an empty seat of a leader counts as seat 1.
    lead_seat = Column(SmallInteger, nullable=True)
    
    # Relationships
    commission = relationship("Commission", back_populates="members")
    user = relationship("User", backref="commission_memberships")
    
    # One active membership per user per commission; two active leaders (seats 1 and 2) and one
    # active vice per commission (EB-116). Former memberships (left_at set) are kept.
    __table_args__ = (
        Index('idx_commission_members_commission', 'commission_id'),
        Index('idx_commission_members_user', 'user_id'),
        Index(
            'uq_commission_members_active', 'commission_id', 'user_id',
            unique=True, postgresql_where=text("left_at IS NULL"),
        ),
        Index(
            'uq_commission_members_active_role', 'commission_id', 'role', text('coalesce(lead_seat, 1)'),
            unique=True, postgresql_where=text("role IN ('leader','vice') AND left_at IS NULL"),
        ),
        CheckConstraint("role IN ('leader','vice','member')", name="ck_commission_members_role"),
        CheckConstraint(
            "lead_seat IS NULL OR (role = 'leader' AND lead_seat IN (1, 2))",
            name="ck_commission_members_lead_seat",
        ),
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
    # publish_session_resources, publish_minutes, manage_session_plan (Activités: session
    # plan and work groups), manage_awards (management of the Awards, EB-010)
    capability = Column(Text, nullable=False)
    granted_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "capability IN ('publish_session_resources','publish_minutes','manage_session_plan','manage_awards')",
            name="ck_commission_permissions_capability",
        ),
        # One active (not revoked) capability per commission (EB-010).
        Index(
            'uq_commission_permissions_active', 'commission_id', 'capability',
            unique=True, postgresql_where=text("revoked_at IS NULL"),
        ),
    )
