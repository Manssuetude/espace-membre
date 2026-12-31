"""Mails about feedback and questionnaires. Mixin of ResendEmailService (app/services/email_service.py), EM-086."""
from typing import Optional


class FeedbackQuestionnaireEmails:
    def send_feedback_created_email(
        self,
        to_email: str,
        to_name: str,
        subject_line: str,
        category: str,
        feedback_type: str,
        rating: Optional[int] = None
    ) -> bool:
        """Send email to admins when a new feedback is created."""
        subject = f"Nouveau feedback reçu - {self.from_name}"
        details = {
            "Sujet": subject_line,
            "Catégorie": category,
            "Type": feedback_type,
        }
        if rating is not None:
            details["Note"] = str(rating)

        html_content = self._render_notification_template(
            name=to_name,
            title="Nouveau feedback",
            message="Un nouveau feedback a été soumis par un membre.",
            details=details,
            action_text="Voir les feedbacks",
            action_url="https://membre.manssuetude.com/feedbacks"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
    
    def send_questionnaire_published_email(
        self,
        to_email: str,
        to_name: str,
        questionnaire_title: str,
        end_date: Optional[str] = None
    ) -> bool:
        """Send email when a questionnaire is published."""
        end_date_text = f" jusqu'au {end_date}" if end_date else ""
        subject = f"Nouveau questionnaire : {questionnaire_title} - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Nouveau questionnaire",
            message=f"Un nouveau questionnaire est disponible{end_date_text}. Merci de prendre quelques minutes pour le compléter.",
            details={
                "Titre": questionnaire_title
            },
            action_text="Répondre au questionnaire",
            action_url="https://membre.manssuetude.com/questionnaires"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
