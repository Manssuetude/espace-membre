"""Mails of the library. Mixin of ResendEmailService (app/services/email_service.py), EM-086."""
from typing import Optional


class LibraryEmails:
    def send_library_queue_offer_email(
        self,
        to_email: str,
        to_name: str,
        book_title: str,
        offer_expires_at: Optional[str] = None,
    ) -> bool:
        """Send email when user is next in queue for a book."""
        expires_text = f" avant le {offer_expires_at}" if offer_expires_at else ""
        subject = f"Un livre vous attend : {book_title} - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Livre disponible pour vous",
            message=f"Bonne nouvelle ! Vous êtes prioritaire pour emprunter « {book_title} ». Merci de confirmer{expires_text}.",
            action_text="Voir la bibliothèque",
            action_url="https://membre.manssuetude.com/association/bibliotheque",
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )

    def send_library_wishlist_match_email(
        self,
        to_email: str,
        to_name: str,
        book_title: str,
        book_author: Optional[str] = None,
    ) -> bool:
        """Send email when a wishlist item matches a newly listed book."""
        author_text = f" de {book_author}" if book_author else ""
        subject = f"Wishlist: livre trouvé - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Livre trouvé dans la bibliothèque",
            message=f"Le livre « {book_title} »{author_text} vient d'être ajouté et correspond à votre wishlist.",
            action_text="Voir le livre",
            action_url="https://membre.manssuetude.com/association/bibliotheque",
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )

    def send_library_loan_due_reminder_email(
        self,
        to_email: str,
        to_name: str,
        book_title: str,
        due_at: Optional[str] = None,
    ) -> bool:
        """Send loan due reminder email."""
        due_text = f" (date limite: {due_at})" if due_at else ""
        subject = f"Rappel de retour de livre - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Rappel de retour",
            message=f"Le prêt de « {book_title} » arrive bientôt à échéance{due_text}.",
            action_text="Voir mes prêts",
            action_url="https://membre.manssuetude.com/association/bibliotheque",
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )

    def send_library_loan_created_email(
        self,
        to_email: str,
        to_name: str,
        book_title: str,
        due_at: Optional[str] = None,
        role: str = "borrower",
    ) -> bool:
        """Send email when a loan is created."""
        due_text = f" Date limite estimée : {due_at}." if due_at else ""
        if role == "owner":
            title = "Prêt créé"
            message = (
                f"Le prêt pour « {book_title} » a été créé. "
                f"Pensez à confirmer l'échange au moment de la remise.{due_text}"
            )
        else:
            title = "Votre prêt est créé"
            message = (
                f"Votre prêt pour « {book_title} » a été créé. "
                f"Le prêt sera actif dès confirmation de l'échange par les deux parties.{due_text}"
            )

        subject = f"Prêt créé : {book_title} - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title=title,
            message=message,
            action_text="Voir la bibliothèque",
            action_url="https://membre.manssuetude.com/association/bibliotheque",
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )

    def send_library_owner_request_ready_email(
        self,
        to_email: str,
        to_name: str,
        book_title: str,
        requester_name: Optional[str] = None,
    ) -> bool:
        """Send email to book owner when a request is accepted and loan can be created."""
        requester_text = f" par {requester_name}" if requester_name else ""
        subject = f"Demande prête pour prêt : {book_title} - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Demande prête",
            message=(
                f"Le livre « {book_title} » a une demande acceptée{requester_text}. "
                "Vous pouvez maintenant créer le prêt."
            ),
            action_text="Créer le prêt",
            action_url="https://membre.manssuetude.com/association/bibliotheque",
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
