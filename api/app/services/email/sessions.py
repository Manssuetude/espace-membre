"""Mails about sessions. Mixin of ResendEmailService (app/services/email_service.py), EM-086."""
from typing import Optional


class SessionEmails:
    def send_session_rating_reminder_email(
        self,
        to_email: str,
        to_name: str,
        session_title: str,
        session_date: Optional[str],
        session_id: str
    ) -> bool:
        """Send reminder email to rate a session to attendees."""
        date_text = f" du {session_date}" if session_date else ""
        subject = f"Merci pour votre présence - Donnez votre avis sur la session - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Merci d'être venu !",
            message=f"Merci d'avoir participé à la session « {session_title} »{date_text}. Nous serions ravis d'avoir votre avis.",
            details={
                "Session": session_title,
                "Date": session_date or "—"
            },
            action_text="Noter la session",
            action_url=f"https://membre.manssuetude.com/sessions/{session_id}"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
