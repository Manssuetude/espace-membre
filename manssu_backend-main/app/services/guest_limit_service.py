"""Alert the people in charge of guests when a guest nears or reaches the limit of invited séances."""
from typing import Dict, List

from sqlalchemy.orm import Session

from app.core.permissions import INTEGRATION, normalize
from app.models.commission import Commission, CommissionMember
from app.models.guest_limit_alert import GuestLimitAlert
from app.models.user import User
from app.services.email_service import ResendEmailService
from app.services.integration_service import GUEST_SESSION_LIMIT, IntegrationService

LEVEL_APPROACHING = "approaching"
LEVEL_REACHED = "reached"


class GuestLimitAlertService:
    def __init__(self, db: Session):
        self.db = db

    def run(self) -> Dict[str, int]:
        """Mail the Integration team once per guest and level. Idempotent: an alert already sent is
        remembered. With nobody in charge yet nothing is recorded, so the alert goes out as soon as
        someone is."""
        recipients = self._integration_team()
        if not recipients:
            return {"alerts": 0, "emails": 0}

        mailer = ResendEmailService()
        alerts = emails = 0
        for guest in IntegrationService(self.db).list_guests(decision="pending"):
            consumed = guest["sessionsConsumed"]
            if consumed >= GUEST_SESSION_LIMIT:
                level = LEVEL_REACHED
            elif consumed == GUEST_SESSION_LIMIT - 1:
                level = LEVEL_APPROACHING
            else:
                continue

            already = self.db.query(GuestLimitAlert).filter_by(user_id=guest["id"], level=level).first()
            if already:
                continue

            for person in recipients:
                if self._notify(mailer, person, guest, level, consumed):
                    emails += 1
            self.db.add(GuestLimitAlert(user_id=guest["id"], level=level))
            alerts += 1

        self.db.commit()
        return {"alerts": alerts, "emails": emails}

    def _integration_team(self) -> List[User]:
        """Leaders and members of the active Integration commission, once each, active accounts only."""
        commissions = [
            c for c in self.db.query(Commission).filter(Commission.status == "active")
            if normalize(c.name).startswith(INTEGRATION)
        ]
        if not commissions:
            return []
        ids = {c.leader_id for c in commissions if c.leader_id}
        ids |= {
            user_id
            for (user_id,) in self.db.query(CommissionMember.user_id).filter(
                CommissionMember.commission_id.in_([c.id for c in commissions])
            )
        }
        if not ids:
            return []
        return self.db.query(User).filter(User.id.in_(ids), User.status == "active").all()

    @staticmethod
    def _notify(mailer: ResendEmailService, person: User, guest: dict, level: str, consumed: int) -> bool:
        name = guest["name"]
        if level == LEVEL_REACHED:
            subject = f"Invité à la limite des {GUEST_SESSION_LIMIT} séances : {name}"
            message = (
                f"{name} a assisté à {consumed} séances sur les {GUEST_SESSION_LIMIT} autorisées. "
                "Il est temps de décider : valider l'invité comme membre ou le refuser."
            )
        else:
            subject = f"Invité proche de la limite des {GUEST_SESSION_LIMIT} séances : {name}"
            message = (
                f"{name} a assisté à {consumed} séances sur les {GUEST_SESSION_LIMIT} autorisées. "
                "Sa prochaine séance sera la dernière avant une décision."
            )
        return mailer.send_notification_email(
            to_email=person.email,
            to_name=f"{person.first_name} {person.last_name}".strip(),
            subject=subject,
            title="Invité à surveiller",
            message=message,
            tags=["guest-limit", "notification"],
        )
