# PERMANENT MODEL — unlike the per-edition tables in app/models/award.py (categories,
# nominations, candidates, votes, winners), which get wiped and rebuilt each year via
# reset_all, these rows are never deleted when an edition resets.
# Award wins are a permanent achievement record shown on a member's profile, or on a
# commission's page for a collective prize. Exactly one of user_id/commission_id is set.
from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base
import uuid
from datetime import datetime


class UserAwardWin(Base):
    __tablename__ = "user_award_wins"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id", ondelete="CASCADE"), nullable=True)
    award_name = Column(String(255), nullable=False)
    award_icon = Column(String(10), nullable=True)
    year = Column(Integer, nullable=False)
    is_co_winner = Column(Boolean, nullable=False, default=False)
    awarded_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", backref="award_wins")
    commission = relationship("Commission", backref="award_wins")

    __table_args__ = (
        Index('idx_user_award_wins_user', 'user_id'),
        Index('idx_user_award_wins_commission', 'commission_id'),
        CheckConstraint(
            "(user_id IS NOT NULL AND commission_id IS NULL) OR (user_id IS NULL AND commission_id IS NOT NULL)",
            name="ck_award_win_single_target",
        ),
    )
