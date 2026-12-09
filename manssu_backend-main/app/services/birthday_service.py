"""Happy birthday mails, once a year on the day (Paris time). The age is never mentioned."""
import calendar
from datetime import date, datetime
from typing import Dict

from sqlalchemy.orm import Session

from app.models.user import User
from app.services.email_service import ResendEmailService
from app.services.media_consent_service import paris_date


def _is_birthday(born: date, today: date) -> bool:
    if (born.month, born.day) == (today.month, today.day):
        return True
    # Born on 29 February: celebrated on the 28th in years that have no 29th
    return (born.month, born.day) == (2, 29) and not calendar.isleap(today.year) and (today.month, today.day) == (2, 28)


class BirthdayService:
    def __init__(self, db: Session):
        self.db = db

    def run(self, now: datetime) -> Dict[str, int]:
        """Mail every active member whose birthday is today and who was not wished it this year yet.
        A mail that fails to leave is not marked, so a later run the same day tries again."""
        today = paris_date(now)
        candidates = (
            self.db.query(User)
            .filter(User.status == "active", User.role != "guest", User.date_of_birth.isnot(None))
            .filter((User.last_birthday_mail_year.is_(None)) | (User.last_birthday_mail_year != today.year))
            .all()
        )

        mailer = ResendEmailService()
        sent = 0
        for member in candidates:
            if not _is_birthday(member.date_of_birth, today):
                continue
            ok = mailer.send_notification_email(
                to_email=member.email,
                to_name=f"{member.first_name} {member.last_name}".strip(),
                subject=f"Joyeux anniversaire {member.first_name} !",
                title="Joyeux anniversaire !",
                message="Toute l'équipe de Manssuétude vous souhaite un très bel anniversaire. À bientôt à la prochaine séance.",
                tags=["birthday", "notification"],
            )
            if ok:
                member.last_birthday_mail_year = today.year
                sent += 1
        self.db.commit()
        return {"sent": sent}
