"""Reminder the day before a séance, to everyone registered (members and invited guests).

Goes through the notification center: a member who turned the email off still gets it in the app."""
from datetime import datetime, timedelta
from typing import Dict

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.user import User
from app.services.media_consent_service import paris_date
from app.services.notification_service import NotificationService


class SessionReminderService:
    def __init__(self, db: Session):
        self.db = db

    def run(self, now: datetime) -> Dict[str, int]:
        """Remind everyone registered for a séance happening tomorrow (Paris), once per séance.
        The cron runs once a day, so "24 hours before" means the day before."""
        tomorrow = paris_date(now) + timedelta(days=1)
        sessions = (
            self.db.query(SessionModel)
            .filter(
                SessionModel.date == tomorrow,
                SessionModel.status != "cancelled",
                SessionModel.reminder_24h_sent_at.is_(None),
            )
            .all()
        )

        notifier = NotificationService(self.db)
        people = emails = 0
        for session in sessions:
            title = f"Rappel : « {session.title} » demain"
            message = self._message(session)
            link = f"/sessions/{session.id}"
            for user in self._registered(session):
                people += 1
                if notifier.notify(
                    user, "session_reminder_24h", title, message, link=link,
                    action_text="Voir la séance", action_url=f"{settings.FRONTEND_BASE_URL.rstrip('/')}{link}",
                ):
                    emails += 1
            session.reminder_24h_sent_at = now
            self.db.commit()
        return {"sessions": len(sessions), "people": people, "emails": emails}

    def _registered(self, session: SessionModel):
        return (
            self.db.query(User)
            .join(SessionRegistration, SessionRegistration.user_id == User.id)
            .filter(SessionRegistration.session_id == session.id, User.status == "active")
            .all()
        )

    @staticmethod
    def _message(session: SessionModel) -> str:
        when = session.start_time.strftime("%H:%M") if session.start_time else "horaire à venir"
        where = "en ligne" if session.is_online else "sur place"
        return f"La séance « {session.title} » a lieu demain à {when} ({where})."
