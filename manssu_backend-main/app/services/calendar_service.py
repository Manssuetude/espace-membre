"""Personal calendar subscription: a private link to an iCalendar feed of the séances and deadlines.

The link carries a secret token, so any calendar app can subscribe without logging in. Rotating the token
invalidates the old link. Members see every upcoming séance; a guest only the ones they are invited to."""
import secrets
from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.ical import Event, build_calendar
from app.models.poll import Poll
from app.models.questionnaire import Questionnaire
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.theme import ThemeProposalWindow
from app.models.user import User
from app.services.session_service import SESSION_TIMEZONE

PAST_DAYS = 30
DEFAULT_SESSION_DURATION = timedelta(hours=2)


def _to_utc(day: date, at: time) -> datetime:
    return datetime.combine(day, at, tzinfo=SESSION_TIMEZONE).astimezone(timezone.utc).replace(tzinfo=None)


class CalendarService:
    def __init__(self, db: Session):
        self.db = db

    # --- the private link ----------------------------------------------------------------------------------

    def get_or_create_token(self, user: User) -> str:
        if not user.calendar_token:
            user.calendar_token = secrets.token_urlsafe(32)
            self.db.commit()
        return user.calendar_token

    def rotate_token(self, user: User) -> str:
        """A new link; the previous one stops working."""
        user.calendar_token = secrets.token_urlsafe(32)
        self.db.commit()
        return user.calendar_token

    @staticmethod
    def urls(token: str, public_base: str) -> dict:
        https = f"{public_base.rstrip('/')}/api/v1/calendar/feed/{token}.ics"
        return {"url": https, "webcal": "webcal://" + https.split("://", 1)[1]}

    def find_user(self, token: str) -> Optional[User]:
        """The active account behind a token, or None."""
        if not token:
            return None
        return (
            self.db.query(User)
            .filter(User.calendar_token == token, User.status == "active")
            .first()
        )

    # --- the feed -------------------------------------------------------------------------------------------

    def feed(self, user: User, now: Optional[datetime] = None) -> str:
        now = now or datetime.utcnow()
        events = self._session_events(user, now) + self._deadline_events(user, now)
        return build_calendar("Manssuétude", events, now)

    def _session_events(self, user: User, now: datetime) -> List[Event]:
        query = self.db.query(SessionModel).filter(
            SessionModel.date.isnot(None),
            SessionModel.status != "cancelled",
            SessionModel.date >= now.date() - timedelta(days=PAST_DAYS),
        )
        registered = {
            session_id
            for (session_id,) in self.db.query(SessionRegistration.session_id).filter(SessionRegistration.user_id == user.id)
        }
        if user.role == "guest":
            query = query.filter(SessionModel.id.in_(registered)) if registered else query.filter(False)

        events = []
        for session in query.order_by(SessionModel.date, SessionModel.start_time).all():
            link = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/sessions/{session.id}"
            if session.start_time:
                start = _to_utc(session.date, session.start_time)
                end = _to_utc(session.date, session.end_time) if session.end_time else start + DEFAULT_SESSION_DURATION
                if end <= start:  # ends after midnight
                    end += timedelta(days=1)
            else:
                start, end = session.date, session.date + timedelta(days=1)
            where = "En ligne" if session.is_online else (session.location_address or None)
            notes = [session.description] if session.description else []
            if session.id in registered:
                notes.append("Vous êtes inscrit(e).")
            events.append(
                Event(
                    uid=f"session-{session.id}@manssuetude",
                    summary=session.title,
                    start=start,
                    end=end,
                    description="\n".join(notes) or None,
                    location=where,
                    url=link,
                )
            )
        return events

    def _deadline_events(self, user: User, now: datetime) -> List[Event]:
        """Deadlines members act on. Guests are not asked to vote or answer, so they get none."""
        if user.role == "guest":
            return []
        today = now.date()
        events: List[Event] = []

        for poll in self.db.query(Poll).filter(Poll.status == "active", Poll.end_date.isnot(None), Poll.end_date >= today):
            events.append(self._deadline(f"poll-{poll.id}", f"Fin du sondage : {poll.title}", poll.end_date, "/polls"))
        for questionnaire in self.db.query(Questionnaire).filter(
            Questionnaire.status == "published", Questionnaire.end_date.isnot(None), Questionnaire.end_date >= today
        ):
            events.append(
                self._deadline(
                    f"questionnaire-{questionnaire.id}", f"Fin du questionnaire : {questionnaire.title}",
                    questionnaire.end_date, "/questionnaires",
                )
            )
        for window in self.db.query(ThemeProposalWindow).filter(
            ThemeProposalWindow.is_active.is_(True), ThemeProposalWindow.end_date >= now
        ):
            events.append(
                self._deadline(f"theme-window-{window.id}", "Fin des propositions de thèmes", window.end_date.date(), "/themes")
            )
        return events

    @staticmethod
    def _deadline(uid: str, summary: str, day: date, path: str) -> Event:
        return Event(
            uid=f"{uid}@manssuetude",
            summary=summary,
            start=day,
            end=day + timedelta(days=1),
            url=f"{settings.FRONTEND_BASE_URL.rstrip('/')}{path}",
        )
