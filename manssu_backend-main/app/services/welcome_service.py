"""The welcome flow of a new member (CDC section 5).

Validation (guest becomes member): welcome mail 1 to the person, and a notice to the people who
must confirm the membership. Confirmation: welcome mail 2 (rules, start of the contribution, useful
links). Both mails come from editable templates."""
import logging
from typing import List

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.permissions import INTEGRATION, SECRETARIAT, commission_people
from app.models.user import User
from app.services.email_service import ResendEmailService
from app.services.email_template_defaults import WELCOME_CONFIRMED, WELCOME_MEMBER
from app.services.email_template_service import EmailTemplateService

logger = logging.getLogger(__name__)


class WelcomeMailService:
    def __init__(self, db: Session):
        self.db = db
        self.templates = EmailTemplateService(db)
        self.mailer = ResendEmailService()

    def send_welcome_member(self, user: User) -> bool:
        """Mail 1: right when the guest becomes a member."""
        return self._send(WELCOME_MEMBER, user)

    def send_welcome_confirmed(self, user: User) -> bool:
        """Mail 2: once the membership was confirmed."""
        return self._send(WELCOME_CONFIRMED, user)

    def _send(self, key: str, user: User) -> bool:
        rendered = self.templates.render(key, user)
        return self.mailer.send_template_email(
            to_email=user.email,
            to_name=f"{user.first_name} {user.last_name}".strip(),
            subject=rendered.subject,
            title=rendered.subject,
            body_html=rendered.body_html,
            attachments=rendered.attachments,
            tags=["welcome", key],
        )

    def responsables_to_confirm(self) -> List[User]:
        """Whoever must confirm a new member: the Secretariat (leader and members) and the leaders of
        the Integration commission."""
        people = {u.id: u for u in commission_people(self.db, (SECRETARIAT,))}
        people.update({u.id: u for u in commission_people(self.db, (INTEGRATION,), leaders_only=True)})
        return list(people.values())

    def notify_responsables_of_validation(self, member: User, actor: User = None) -> int:
        """Tell the Secretariat and the Integration leaders that someone was validated and must be
        confirmed. Returns how many were mailed."""
        by = f" par {actor.first_name} {actor.last_name}".rstrip() if actor else ""
        name = f"{member.first_name} {member.last_name}".strip()
        sent = 0
        for person in self.responsables_to_confirm():
            ok = self.mailer.send_notification_email(
                to_email=person.email,
                to_name=f"{person.first_name} {person.last_name}".strip(),
                subject=f"Nouveau membre à confirmer : {name}",
                title="Nouveau membre à confirmer",
                message=(
                    f"{name} vient d'être validé(e) comme membre{by}. "
                    "Merci de confirmer son adhésion et le démarrage de sa cotisation."
                ),
                action_text="Ouvrir l'Espace Membre",
                action_url=settings.FRONTEND_BASE_URL,
                tags=["welcome", "to-confirm"],
            )
            sent += 1 if ok else 0
        return sent
