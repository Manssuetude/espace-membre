"""Mails about commissions. Mixin of ResendEmailService (app/services/email_service.py), EM-086."""
from app.core.config import settings


class CommissionEmails:
    def send_commission_application_created_email(
        self,
        to_email: str,
        to_name: str,
        applicant_name: str,
        commission_name: str,
        commission_id: str
    ) -> bool:
        """Send email to leader/admins when a new commission application is submitted"""
        subject = f"Nouvelle candidature pour la commission {commission_name} - {self.from_name}"
        frontend_url = getattr(settings, 'FRONTEND_BASE_URL', 'https://membre.manssuetude.com')
        html_content = self._render_notification_template(
            name=to_name,
            title="Nouvelle candidature",
            message=f"Une nouvelle candidature a été soumise pour rejoindre la commission « {commission_name} ».",
            details={
                "Candidat": applicant_name,
                "Commission": commission_name
            },
            action_text="Voir la candidature",
            action_url=f"{frontend_url}/association/commissions/{commission_id}"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
