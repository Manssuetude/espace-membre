"""Sending one mail through Resend: payload, allowlist, masked logs (EM-086)."""
import logging
import requests
from typing import Optional, List
from html import unescape
import re

from app.core.config import settings
from app.core.email_allowlist import is_allowed_recipient
from app.core.log_privacy import mask_email

logger = logging.getLogger(__name__)


def strip_tags(html: str) -> str:
    """
    Strip HTML tags from a string.
    
    Args:
        html: HTML string
        
    Returns:
        Plain text string
    """
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', html)
    # Decode HTML entities
    text = unescape(text)
    # Clean up whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    return text


class EmailSender:
    """
    Service for sending transactional emails via Resend.
    """

    API_URL = "https://api.resend.com/emails"

    def __init__(self):
        self.api_key = getattr(settings, 'RESEND_API_KEY', '')
        self.from_email = getattr(settings, 'RESEND_FROM_EMAIL', 'contact@manssuetude.com')
        self.from_name = getattr(settings, 'RESEND_FROM_NAME', 'Manssuétude')

        logger.info(f"📧 ResendEmailService initialized")
        logger.info(f"   From: {self.from_name} <{self.from_email}>")
        logger.info(f"   API Key: {'✅ Configured' if self.api_key else '❌ Not configured'}")

        if not self.api_key:
            logger.warning("⚠️ RESEND_API_KEY not configured - emails will not be sent")

    def _build_payload(
        self,
        to_email: str,
        to_name: Optional[str],
        subject: str,
        html_content: str,
        text_content: Optional[str] = None,
        reply_to: Optional[str] = None,
    ) -> dict:
        """The Resend message for one recipient, shared by _send_email and the batch sends
        (app/services/bulk_email_service.py)."""
        payload = {
            "from": f"{self.from_name} <{self.from_email}>",
            "to": [f"{to_name} <{to_email}>" if to_name else to_email],
            "subject": subject,
            "html": html_content,
            "text": text_content or strip_tags(html_content),
        }
        if reply_to:
            payload["reply_to"] = [reply_to]
        return payload

    def _send_email(
        self,
        to_email: str,
        to_name: Optional[str] = None,
        subject: str = "",
        html_content: str = "",
        text_content: Optional[str] = None,
        reply_to: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> bool:
        """
        Send an email via the Resend API.

        Args:
            to_email: Recipient email address
            to_name: Recipient name (optional)
            subject: Email subject
            html_content: HTML email body
            text_content: Plain text email body (optional, auto-generated from HTML if not provided)
            reply_to: Reply-to email address (optional)
            tags: List of tags for tracking (optional, not used by Resend the same way)

        Returns:
            bool: True if email sent successfully, False otherwise
        """
        logger.info("=" * 80)
        logger.info(f"📧 Sending email via Resend")
        logger.info(f"   To: {mask_email(to_email)}")
        logger.info(f"   Subject: {subject}")
        logger.info(f"   From: {self.from_name} <{self.from_email}>")

        if not self.api_key:
            logger.error("❌ Cannot send email: RESEND_API_KEY not configured")
            return False

        if not to_email:
            logger.error("❌ Cannot send email: recipient email is required")
            return False

        if not is_allowed_recipient(to_email):
            # EMAIL_ALLOWED_DOMAINS (outside production): not sent, and not an error.
            logger.info(f"⏭️ Email skipped (EMAIL_ALLOWED_DOMAINS): {mask_email(to_email)}")
            return True

        # Generate text content from HTML if not provided
        if not text_content:
            text_content = strip_tags(html_content)
            logger.debug(f"   Generated text content from HTML ({len(text_content)} chars)")
        else:
            logger.debug(f"   Using provided text content ({len(text_content)} chars)")

        logger.debug(f"   HTML content length: {len(html_content)} chars")

        payload = self._build_payload(to_email, to_name, subject, html_content, text_content, reply_to)
        return self._post(payload, to_email)

    def _post(self, payload: dict, to_email: str) -> bool:
        """POST /emails to Resend; True on 200 or 201."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            logger.info(f"   Sending request to Resend API...")
            response = requests.post(self.API_URL, json=payload, headers=headers, timeout=30)
            logger.info(f"   Response Status: {response.status_code}")

            if response.status_code in (200, 201):
                logger.info(f"✅ Email sent successfully via Resend to {mask_email(to_email)}")
                logger.info("=" * 80)
                return True
            else:
                logger.error(f"❌ Failed to send email to {mask_email(to_email)}")
                logger.error(f"   Status Code: {response.status_code}")
                logger.error(f"   Response: {response.text}")
                logger.error("=" * 80)
                return False

        except requests.exceptions.Timeout as e:
            logger.error(f"❌ Timeout sending email to {mask_email(to_email)}: {str(e)}")
            logger.error("=" * 80)
            return False
        except requests.exceptions.RequestException as e:
            logger.error(f"❌ Request error sending email to {mask_email(to_email)}: {str(e)}")
            logger.error("=" * 80)
            return False
        except Exception as e:
            logger.error(f"❌ Unexpected error sending email: {e}")
            logger.exception("Full exception traceback:")
            logger.error("=" * 80)
            return False
