"""Mail of the login code. Mixin of ResendEmailService (app/services/email_service.py), EM-086."""


class AuthEmails:
    def send_otp_email(self, to_email: str, to_name: str, otp_code: str) -> bool:
        """Send OTP code email"""
        subject = f"Code de vérification - {self.from_name}"
        html_content = self._render_notification_template(
            name=to_name,
            title="Code de vérification",
            message=f"Votre code de vérification est :",
            details={"Code": f"<strong style='font-size: 24px; color: #dc2626;'>{otp_code}</strong>"},
            action_text=None,
            action_url=None,
            custom_content="<p style='color: #6b7280; font-size: 14px;'>Ce code est valide pendant 10 minutes.</p>"
        )
        return self._send_email(
            to_email=to_email,
            to_name=to_name,
            subject=subject,
            html_content=html_content
        )
