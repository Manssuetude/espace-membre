"""Mails about the member's account. Mixin of ResendEmailService (app/services/email_service.py), EM-086."""
from typing import Optional

from app.core.config import settings


class AccountEmails:
    def send_welcome_email(
        self,
        to_email: str,
        to_name: str,
        temporary_password: Optional[str] = None
    ) -> bool:
        """Send welcome email to a new user"""
        subject = f"Bienvenue sur {self.from_name} !"
        
        password_section = ""
        if temporary_password:
            password_section = f"""
            <div style="background-color: #fef2f2; border: 2px solid #fca5a5; padding: 20px; margin: 20px 0; border-radius: 8px;">
                <p style="margin: 0 0 10px 0; font-weight: 600; color: #dc2626;">Vos identifiants de connexion :</p>
                <p style="margin: 5px 0;"><strong>Email :</strong> {to_email}</p>
                <p style="margin: 5px 0;"><strong>Mot de passe temporaire :</strong> <span style="font-family: monospace; background-color: #fee2e2; padding: 4px 8px; border-radius: 4px;">{temporary_password}</span></p>
                <p style="margin: 10px 0 0 0; font-size: 14px; color: #6b7280;">⚠️ Pour des raisons de sécurité, veuillez changer ce mot de passe lors de votre première connexion.</p>
            </div>
            """
        
        html_content = self._render_notification_template(
            name=to_name,
            title="Bienvenue !",
            message=f"Votre compte a été créé avec succès. Nous sommes ravis de vous accueillir dans notre communauté !",
            details=None,
            action_text="Accéder à la plateforme",
            action_url="https://membre.manssuetude.com",
            custom_content=password_section
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )

    def send_guest_promoted_to_member_email(
        self,
        to_email: str,
        to_name: str
    ) -> bool:
        """Send congratulations email when a guest is promoted to member"""
        subject = f"Félicitations ! Vous êtes maintenant membre - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Félicitations, vous êtes membre !",
            message="Votre compte invité a été promu en compte membre. Bienvenue officiellement dans la communauté !",
            details={
                "Nouveau statut": "Membre"
            },
            action_text="Accéder à la plateforme",
            action_url="https://membre.manssuetude.com"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
    
    def send_email_changed_notification(
        self,
        to_email: str,
        to_name: str,
        old_email: str,
        new_email: str
    ) -> bool:
        """Send email notification when user's email address is changed"""
        subject = f"Modification de votre adresse email - {self.from_name}"
        
        email_info = f"""
        <div style="background-color: #f0f9ff; border: 2px solid #93c5fd; padding: 20px; margin: 20px 0; border-radius: 8px;">
            <p style="margin: 0 0 10px 0; font-weight: 600; color: #1e40af;">Votre adresse email a été modifiée :</p>
            <p style="margin: 5px 0;"><strong>Ancienne adresse :</strong> {old_email}</p>
            <p style="margin: 5px 0;"><strong>Nouvelle adresse :</strong> <span style="color: #1e40af; font-weight: 600;">{new_email}</span></p>
            <p style="margin: 10px 0 0 0; font-size: 14px; color: #6b7280;">Vous recevrez désormais tous les emails à cette nouvelle adresse.</p>
        </div>
        """
        
        html_content = self._render_notification_template(
            name=to_name,
            title="Adresse email modifiée",
            message=f"Votre adresse email a été modifiée par un administrateur. Vous recevrez désormais tous les emails à votre nouvelle adresse.",
            details=None,
            action_text="Accéder à la plateforme",
            action_url="https://membre.manssuetude.com",
            custom_content=email_info
        )
        return self._send_email(
            to_email=new_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
    
    def send_account_suspended_email(
        self,
        to_email: str,
        to_name: str
    ) -> bool:
        """Send email notification when user account is suspended"""
        subject = f"Compte suspendu - {self.from_name}"
        
        contact_info = f"""
        <div style="background-color: #fef2f2; border: 2px solid #fca5a5; padding: 20px; margin: 20px 0; border-radius: 8px;">
            <p style="margin: 0 0 10px 0; font-weight: 600; color: #dc2626;">Besoin d'aide ?</p>
            <p style="margin: 5px 0; font-size: 14px; color: #1f2937;">Si vous avez des questions concernant cette suspension, n'hésitez pas à contacter les administrateurs :</p>
            <p style="margin: 10px 0 5px 0;"><strong style="color: #dc2626;">Email :</strong> <a href="mailto:contact@manssuetude.com" style="color: #dc2626; text-decoration: underline;">contact@manssuetude.com</a></p>
        </div>
        """
        
        html_content = self._render_notification_template(
            name=to_name,
            title="Compte suspendu",
            message=f"Votre compte a été suspendu par un administrateur. Vous ne pouvez plus accéder à la plateforme pour le moment.",
            details=None,
            action_text=None,
            action_url=None,
            custom_content=contact_info
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
    
    def send_account_unsuspended_email(
        self,
        to_email: str,
        to_name: str
    ) -> bool:
        """Send email notification when user account is unsuspended"""
        subject = f"Compte réactivé - {self.from_name}"
        
        frontend_url = getattr(settings, 'FRONTEND_BASE_URL', 'http://localhost:8080')
        html_content = self._render_notification_template(
            name=to_name,
            title="Compte réactivé",
            message=f"Votre compte a été réactivé par un administrateur. Vous pouvez maintenant accéder à la plateforme normalement.",
            details=None,
            action_text="Accéder à la plateforme",
            action_url=f"{frontend_url}/login",
            custom_content=None
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
    
    # ==================== Commission Emails ====================
