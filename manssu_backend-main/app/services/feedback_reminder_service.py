"""Ask attendees for their opinion after a séance, without an admin having to trigger it.

Uses the existing per séance reminder (`SessionService.send_session_rating_reminder_for_session`), which
only mails people who attended and did not rate yet, and marks the séance so it happens once."""
from datetime import datetime, timedelta
from typing import Dict

from sqlalchemy.orm import Session

from app.models.session import Session as SessionModel
from app.services.media_consent_service import paris_date
from app.services.session_service import SessionService

LOOKBACK_DAYS = 7


class FeedbackReminderService:
    def __init__(self, db: Session):
        self.db = db

    def run(self, now: datetime) -> Dict[str, int]:
        """Remind about every completed séance of the last week, from the day after it, not yet reminded."""
        today = paris_date(now)
        sessions = (
            self.db.query(SessionModel)
            .filter(
                SessionModel.status == "completed",
                SessionModel.date < today,
                SessionModel.date >= today - timedelta(days=LOOKBACK_DAYS),
                SessionModel.rating_reminder_sent.isnot(True),
            )
            .all()
        )
        service = SessionService(self.db)
        for session in sessions:
            service.send_session_rating_reminder_for_session(str(session.id))
        return {"sessions": len(sessions)}
