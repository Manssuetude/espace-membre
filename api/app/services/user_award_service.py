# PERMANENT SERVICE — see app/models/user_award.py
from sqlalchemy.orm import Session
from typing import List

from app.models.user_award import UserAwardWin
from app.schemas.user_award import UserAwardWinResponse


class UserAwardService:
    def __init__(self, db: Session):
        self.db = db

    def _to_response(self, w: UserAwardWin) -> UserAwardWinResponse:
        return UserAwardWinResponse(
            id=str(w.id),
            awardName=w.award_name,
            awardIcon=w.award_icon,
            year=w.year,
            isCoWinner=w.is_co_winner,
            awardedAt=w.awarded_at.isoformat() if w.awarded_at else None,
        )

    def get_wins_for_user(self, user_id: str) -> List[UserAwardWinResponse]:
        wins = self.db.query(UserAwardWin).filter(UserAwardWin.user_id == user_id).order_by(
            UserAwardWin.year.desc(), UserAwardWin.awarded_at.desc()
        ).all()
        return [self._to_response(w) for w in wins]

    def get_wins_for_commission(self, commission_id: str) -> List[UserAwardWinResponse]:
        wins = self.db.query(UserAwardWin).filter(UserAwardWin.commission_id == commission_id).order_by(
            UserAwardWin.year.desc(), UserAwardWin.awarded_at.desc()
        ).all()
        return [self._to_response(w) for w in wins]
