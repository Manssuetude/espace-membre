"""Before each séance, tell the Communication Digitale team who refuses photos or videos, so the
restriction is known beforehand instead of discovered on the spot."""
from datetime import datetime, timedelta, timezone
from typing import Dict, List

from sqlalchemy.orm import Session

from app.core.permissions import COMMUNICATION_DIGITALE, commission_people
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.user import User
from app.services.email_service import ResendEmailService
from app.services.session_service import SESSION_TIMEZONE


def paris_date(now: datetime):
    """The calendar day in Paris for a naive UTC datetime."""
    return now.replace(tzinfo=timezone.utc).astimezone(SESSION_TIMEZONE).date()


class MediaConsentDigestService:
    def __init__(self, db: Session):
        self.db = db

    def run(self, now: datetime) -> Dict[str, int]:
        """Mail the team about every séance happening today or tomorrow (Paris) not announced yet.
        Idempotent: an announced séance is marked. With nobody to tell, nothing is marked, so the
        mail goes out as soon as the team exists."""
        recipients = commission_people(self.db, (COMMUNICATION_DIGITALE,))
        if not recipients:
            return {"sessions": 0, "emails": 0}

        today = paris_date(now)
        sessions = (
            self.db.query(SessionModel)
            .filter(
                SessionModel.date.isnot(None),
                SessionModel.date >= today,
                SessionModel.date <= today + timedelta(days=1),
                SessionModel.status != "cancelled",
                SessionModel.media_digest_sent_at.is_(None),
            )
            .order_by(SessionModel.date, SessionModel.start_time)
            .all()
        )

        mailer = ResendEmailService()
        emails = 0
        for session in sessions:
            restrictions = self._restrictions(session)
            for person in recipients:
                if self._notify(mailer, person, session, restrictions):
                    emails += 1
            session.media_digest_sent_at = now
        self.db.commit()
        return {"sessions": len(sessions), "emails": emails}

    def _restrictions(self, session: SessionModel) -> List[str]:
        """'Name (photo)', 'Name (vidéo)' or 'Name (photo et vidéo)' for each registered member who refuses."""
        members = (
            self.db.query(User)
            .join(SessionRegistration, SessionRegistration.user_id == User.id)
            .filter(
                SessionRegistration.session_id == session.id,
                User.role != "guest",
                User.status == "active",
                (User.photo_refused.is_(True)) | (User.video_refused.is_(True)),
            )
            .order_by(User.last_name, User.first_name)
            .all()
        )
        labels = []
        for member in members:
            what = "photo et vidéo" if member.photo_refused and member.video_refused else (
                "photo" if member.photo_refused else "vidéo"
            )
            labels.append(f"{member.first_name} {member.last_name}".strip() + f" ({what})")
        return labels

    @staticmethod
    def _notify(mailer: ResendEmailService, person: User, session: SessionModel, restrictions: List[str]) -> bool:
        when = session.date.strftime("%d/%m/%Y")
        if restrictions:
            message = f"Séance « {session.title} » du {when}. Des membres inscrits refusent les photos ou les vidéos."
            details = {"Membres concernés": ", ".join(restrictions)}
        else:
            message = f"Séance « {session.title} » du {when}. Aucune restriction connue parmi les membres inscrits."
            details = None
        return mailer.send_notification_email(
            to_email=person.email,
            to_name=f"{person.first_name} {person.last_name}".strip(),
            subject=f"Droit à l'image : {session.title}",
            title="Droit à l'image avant la séance",
            message=message,
            details=details,
            tags=["media-consent", "notification"],
        )
