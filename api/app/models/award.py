from sqlalchemy import Column, String, Integer, Boolean, Text, DateTime, ForeignKey, Index, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base
import uuid
from datetime import datetime


class AwardCategory(Base):
    __tablename__ = "award_categories"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Edition of the prize, the same year as award_settings.edition_year of that edition.
    edition_year = Column(Integer, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    icon = Column(String(10), nullable=True)  # emoji
    target_type = Column(String(20), nullable=False, default="member")  # member, commission
    nominations_open = Column(Boolean, nullable=False, default=True)
    results_published_at = Column(DateTime, nullable=True)
    order_index = Column(Integer, default=0)
    reveal_at = Column(DateTime, nullable=True)  # when this category is revealed during the teasing phase
    ceremony_order = Column(Integer, nullable=True)  # running order during the ceremony; falls back to order_index
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    nominations = relationship("AwardNomination", back_populates="category", cascade="all, delete-orphan")
    candidates = relationship("AwardCandidate", back_populates="category", cascade="all, delete-orphan")
    winners = relationship("AwardWinner", back_populates="category", cascade="all, delete-orphan")


class AwardNomination(Base):
    __tablename__ = "award_nominations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id = Column(UUID(as_uuid=True), ForeignKey("award_categories.id", ondelete="CASCADE"), nullable=False)
    nominated_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    nominated_commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id", ondelete="CASCADE"), nullable=True)
    proposed_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    category = relationship("AwardCategory", back_populates="nominations")
    nominated_user = relationship("User", foreign_keys=[nominated_user_id])
    nominated_commission = relationship("Commission", foreign_keys=[nominated_commission_id])
    proposed_by = relationship("User", foreign_keys=[proposed_by_user_id])

    # A member can propose several nominees per category, but not the same nominee twice
    __table_args__ = (
        Index('idx_award_nominations_category', 'category_id'),
        Index('idx_award_nominations_nominated_user', 'nominated_user_id'),
        Index('idx_award_nominations_nominated_commission', 'nominated_commission_id'),
        Index('idx_award_nominations_proposed_by', 'proposed_by_user_id'),
        Index('idx_award_nominations_unique_user', 'category_id', 'proposed_by_user_id', 'nominated_user_id', unique=True),
        Index('idx_award_nominations_unique_commission', 'category_id', 'proposed_by_user_id', 'nominated_commission_id', unique=True),
        CheckConstraint(
            "(nominated_user_id IS NOT NULL AND nominated_commission_id IS NULL) OR "
            "(nominated_user_id IS NULL AND nominated_commission_id IS NOT NULL)",
            name="ck_award_nomination_single_target"
        ),
    )


class AwardCandidate(Base):
    """Final shortlist entry for a category, built by an admin from AwardNomination stats."""
    __tablename__ = "award_candidates"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id = Column(UUID(as_uuid=True), ForeignKey("award_categories.id", ondelete="CASCADE"), nullable=False)
    nominated_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    nominated_commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id", ondelete="CASCADE"), nullable=True)
    nomination_count = Column(Integer, default=0)  # snapshot of how many members proposed this nominee
    votes = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    category = relationship("AwardCategory", back_populates="candidates")
    nominated_user = relationship("User", foreign_keys=[nominated_user_id])
    nominated_commission = relationship("Commission", foreign_keys=[nominated_commission_id])
    award_votes = relationship("AwardVote", back_populates="candidate", cascade="all, delete-orphan")

    __table_args__ = (
        Index('idx_award_candidates_category', 'category_id'),
        Index('idx_award_candidates_unique_user', 'category_id', 'nominated_user_id', unique=True),
        Index('idx_award_candidates_unique_commission', 'category_id', 'nominated_commission_id', unique=True),
        CheckConstraint(
            "(nominated_user_id IS NOT NULL AND nominated_commission_id IS NULL) OR "
            "(nominated_user_id IS NULL AND nominated_commission_id IS NOT NULL)",
            name="ck_award_candidate_single_target"
        ),
    )


class AwardWinner(Base):
    """A winner (or co-winner) recorded for a category, during ceremony preparation.
    Published results and permanent UserAwardWin badges are built from these rows."""
    __tablename__ = "award_winners"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id = Column(UUID(as_uuid=True), ForeignKey("award_categories.id", ondelete="CASCADE"), nullable=False)
    candidate_id = Column(UUID(as_uuid=True), ForeignKey("award_candidates.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    category = relationship("AwardCategory", back_populates="winners")
    candidate = relationship("AwardCandidate")

    __table_args__ = (
        Index('idx_award_winners_category', 'category_id'),
        Index('idx_award_winners_unique', 'category_id', 'candidate_id', unique=True),
    )


class AwardVote(Base):
    __tablename__ = "award_votes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id = Column(UUID(as_uuid=True), ForeignKey("award_categories.id", ondelete="CASCADE"), nullable=False)
    candidate_id = Column(UUID(as_uuid=True), ForeignKey("award_candidates.id", ondelete="CASCADE"), nullable=False)
    voter_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    voted_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    category = relationship("AwardCategory")
    candidate = relationship("AwardCandidate", back_populates="award_votes")
    voter = relationship("User", foreign_keys=[voter_user_id])

    # One vote per member per category
    __table_args__ = (
        Index('idx_award_votes_category', 'category_id'),
        Index('idx_award_votes_candidate', 'candidate_id'),
        Index('idx_award_votes_voter', 'voter_user_id'),
        Index('idx_award_votes_unique', 'category_id', 'voter_user_id', unique=True),
    )


class AwardSettings(Base):
    """Singleton row holding the global nomination-to-vote event window."""
    __tablename__ = "award_settings"

    id = Column(Integer, primary_key=True)
    edition_year = Column(Integer, nullable=False, default=lambda: datetime.utcnow().year)
    teasing_start_at = Column(DateTime, nullable=True)
    nomination_start_at = Column(DateTime, nullable=True)
    nomination_end_at = Column(DateTime, nullable=True)
    vote_start_at = Column(DateTime, nullable=True)
    vote_end_at = Column(DateTime, nullable=True)
    ceremony_session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True)
    email_mode = Column(String(10), nullable=False, default="off")  # off, test, on
    reminder_sent_at = Column(DateTime, nullable=True)  # guards against duplicate J-1 reminder emails
    teasing_email_sent_at = Column(DateTime, nullable=True)
    nominations_open_email_sent_at = Column(DateTime, nullable=True)
    vote_open_email_sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    ceremony_session = relationship("Session", foreign_keys=[ceremony_session_id])
