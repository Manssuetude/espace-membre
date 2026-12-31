"""Mails about theme proposals and polls. Mixin of ResendEmailService (app/services/email_service.py), EM-086."""
from typing import Optional


class ThemePollEmails:
    def send_theme_window_opened_email(
        self,
        to_email: str,
        to_name: str,
        end_date: str
    ) -> bool:
        """Send email notification when theme window opens"""
        subject = f"Fenêtre de propositions de thèmes ouverte - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Fenêtre de propositions ouverte",
            message=f"La fenêtre de propositions de thèmes est maintenant ouverte jusqu'au {end_date}. Partagez vos idées !",
            action_text="Proposer un thème",
            action_url="https://membre.manssuetude.com/themes"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
    
    def send_theme_window_closed_email(
        self,
        to_email: str,
        to_name: str
    ) -> bool:
        """Send email notification when theme window closes"""
        subject = f"Fenêtre de propositions de thèmes fermée - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Fenêtre de propositions fermée",
            message="La fenêtre de propositions de thèmes est maintenant fermée. Merci pour vos contributions !",
            action_text="Voir les thèmes",
            action_url="https://membre.manssuetude.com/proposer-theme"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
    
    def send_theme_poll_created_email(
        self,
        to_email: str,
        to_name: str,
        poll_title: str,
        poll_question: str
    ) -> bool:
        """Send email when theme selection poll is created"""
        subject = f"Sondage de sélection de thème créé - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Sondage créé",
            message=f"Un sondage a été créé pour sélectionner le thème de la prochaine session : '{poll_title}'. La fenêtre de propositions est maintenant fermée.",
            details={
                "Titre": poll_title,
                "Question": poll_question
            },
            action_text="Voter maintenant",
            action_url="https://membre.manssuetude.com/sondages"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
    
    def send_poll_created_email(
        self,
        to_email: str,
        to_name: str,
        poll_title: str,
        poll_question: str,
        end_date: Optional[str] = None
    ) -> bool:
        """Send email when a new poll is created"""
        end_date_text = f" jusqu'au {end_date}" if end_date else ""
        subject = f"Nouveau sondage : {poll_title} - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Nouveau sondage",
            message=f"Un nouveau sondage a été créé{end_date_text} :",
            details={
                "Titre": poll_title,
                "Question": poll_question
            },
            action_text="Voter maintenant",
            action_url="https://membre.manssuetude.com/sondages"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
    
    def send_poll_reminder_email(
        self,
        to_email: str,
        to_name: str,
        poll_title: str,
        poll_question: str,
        end_date: str = None
    ) -> bool:
        """Send reminder email for poll"""
        end_date_text = f" jusqu'au {end_date}" if end_date else ""
        subject = f"Rappel : Sondage à compléter - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Rappel de sondage",
            message=f"Vous n'avez pas encore voté pour le sondage '{poll_title}'{end_date_text}.",
            details={"Question": poll_question},
            action_text="Voter maintenant",
            action_url="https://membre.manssuetude.com/sondages"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
