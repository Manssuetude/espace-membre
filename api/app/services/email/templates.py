"""Common HTML template of the notification mails. Mixin of ResendEmailService (app/services/email_service.py), EM-086."""
from typing import Optional


class NotificationTemplate:
    def _render_notification_template(
        self,
        name: str,
        title: str,
        message: str,
        details: Optional[dict] = None,
        action_text: Optional[str] = None,
        action_url: Optional[str] = None,
        custom_content: Optional[str] = None
    ) -> str:
        """Render notification email template"""
        primary_color = "#dc2626"  # Red-600
        text_color = "#1f2937"  # Gray-800
        
        details_html = ""
        if details:
            details_html = '<div style="background-color: #f9fafb; border-left: 4px solid ' + primary_color + '; padding: 15px; margin: 20px 0; border-radius: 4px;">'
            for key, value in details.items():
                details_html += f'<p style="margin: 5px 0;"><strong>{key}:</strong> {value}</p>'
            details_html += '</div>'
        
        action_button = ""
        if action_text:
            button_style = f"display: inline-block; background-color: {primary_color}; color: white; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: 600; margin: 20px 0;"
            if action_url:
                action_button = f'<div style="text-align: center;"><a href="{action_url}" style="{button_style}">{action_text}</a></div>'
            else:
                action_button = f'<div style="text-align: center;"><span style="{button_style}">{action_text}</span></div>'
        
        custom_html = custom_content or ""
        
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
        </head>
        <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; line-height: 1.6; color: {text_color}; margin: 0; padding: 0; background-color: #f9fafb;">
            <div style="max-width: 600px; margin: 0 auto; padding: 40px 20px;">
                <div style="background-color: white; border-radius: 8px; padding: 40px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                    <div style="text-align: center; margin-bottom: 30px;">
                        <h1 style="color: {primary_color}; margin: 0; font-size: 28px; font-weight: 700;">{self.from_name}</h1>
                    </div>
                    <h2 style="color: {text_color}; font-size: 24px; font-weight: 600; margin-bottom: 20px;">{title}</h2>
                    <p style="color: {text_color}; font-size: 16px; margin-bottom: 10px;">Bonjour {name},</p>
                    <p style="color: {text_color}; font-size: 16px; margin-bottom: 20px;">{message}</p>
                    {custom_html}
                    {details_html}
                    {action_button}
                    <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 30px 0;">
                    <p style="color: #6b7280; font-size: 14px; margin: 0;">Cordialement,<br><strong style="color: {primary_color};">L'équipe {self.from_name}</strong></p>
                </div>
                <p style="text-align: center; color: #9ca3af; font-size: 12px; margin-top: 20px;">Ceci est un email automatique, merci de ne pas y répondre.</p>
            </div>
        </body>
        </html>
        """
        return html
