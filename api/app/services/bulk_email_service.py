"""Grouped e-mails (EM-012): one Resend batch call for up to 100 recipients.

A grouped e-mail (new poll, questionnaire, theme window, Awards phase, reminders, admin
notifications) used to go out one HTTP call per recipient, inside the request: the answer
waited for every send. Each message is now composed with the existing templates of
ResendEmailService, then sent with POST /emails/batch, 100 messages per call. Each
recipient still gets their own e-mail; nobody sees the others' addresses.

Why not a task after the response: on Vercel, the Python function may be frozen or stopped
as soon as the response is sent, and the mails still queued would be lost without a trace.
A batch call is done before the response, so nothing is lost, and it costs one call per 100
recipients instead of one per recipient.

A failing mail does not block the others:
- the batch is sent in permissive validation mode: a refused address is reported in
  "errors" with its index, and the other messages of the batch go out;
- a batch that fails as a whole (timeout, 429, 5xx) is retried once with the same
  Idempotency-Key, so a batch Resend did receive is not sent twice; the next batches go
  out anyway;
- a template that raises for one recipient only skips that recipient.

Outside production, EMAIL_ALLOWED_DOMAINS skips the recipients of other domains
(app/core/email_allowlist.py): they count as skipped, neither sent nor failed.

Logs give the kind of e-mail, the counts and, for a failure, the masked address and the
reason: never the full address nor the content.
"""
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Iterable, List, Optional, TypeVar

import requests

from app.core.email_allowlist import is_allowed_recipient
from app.core.log_privacy import mask_email
from app.services.email_service import ResendEmailService

logger = logging.getLogger(__name__)

T = TypeVar("T")

BATCH_URL = "https://api.resend.com/emails/batch"
MAX_PER_BATCH = 100  # Resend limit for one batch call
RETRY_DELAY_SECONDS = 1.0
RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504}


@dataclass
class BulkSendResult:
    total: int = 0
    sent: int = 0
    failed: int = 0
    skipped: int = 0  # outside EMAIL_ALLOWED_DOMAINS (never in production)
    failed_indexes: List[int] = field(default_factory=list)


class _ComposingEmailService(ResendEmailService):
    """ResendEmailService whose send_* methods build the message instead of sending it."""

    def __init__(self):
        super().__init__()
        self.composed: List[dict] = []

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
        if not to_email:
            raise ValueError("recipient email is required")
        self.composed.append(
            self._build_payload(to_email, to_name, subject, html_content, text_content, reply_to)
        )
        return True


class BulkEmailService:
    """The one service for e-mails sent to several people."""

    def __init__(self):
        self._composer = _ComposingEmailService()

    def send_to_each(
        self,
        kind: str,
        recipients: Iterable[T],
        compose: Callable[[ResendEmailService, T], object],
    ) -> BulkSendResult:
        """Send one e-mail to each recipient.

        compose(mail, recipient) calls one of the usual send_* methods of `mail`, exactly as
        the code did before for a single recipient; the message is collected, not sent.
        kind names the e-mail in the logs (poll_created, theme_window_opened…).
        """
        result = BulkSendResult()
        messages, addresses = self._compose_all(kind, recipients, compose, result)

        if not messages:
            if result.total:
                logger.info(
                    "Grouped e-mail %s: nothing sent, %d failed, %d skipped", kind, result.failed, result.skipped
                )
            return result

        if not self._composer.api_key:
            logger.error("Grouped e-mail %s: RESEND_API_KEY not configured, %d e-mail(s) not sent", kind, len(messages))
            result.failed += len(messages)
            return result

        for start in range(0, len(messages), MAX_PER_BATCH):
            chunk = messages[start:start + MAX_PER_BATCH]
            refused = self._send_batch(kind, chunk, addresses[start:start + MAX_PER_BATCH])
            result.sent += len(chunk) - len(refused)
            result.failed += len(refused)

        logger.info(
            "Grouped e-mail %s: %d recipient(s), %d sent, %d failed, %d skipped",
            kind, result.total, result.sent, result.failed, result.skipped,
        )
        return result

    def _compose_all(self, kind: str, recipients: Iterable[T], compose, result: "BulkSendResult"):
        """Build every message; count the failures and the skipped addresses in result."""
        messages: List[dict] = []
        addresses: List[str] = []
        for recipient in recipients:
            result.total += 1
            before = len(self._composer.composed)
            try:
                compose(self._composer, recipient)
            except Exception as exc:  # one bad recipient must not stop the others
                logger.error("Grouped e-mail %s: message not built (%s)", kind, type(exc).__name__)
                result.failed += 1
                result.failed_indexes.append(result.total - 1)
                continue
            new = self._composer.composed[before:]
            self._composer.composed = self._composer.composed[:before]
            if not new:
                result.failed += 1
                result.failed_indexes.append(result.total - 1)
                continue
            for message in new:
                address = _bare_address(message["to"][0])
                if not is_allowed_recipient(address):
                    result.skipped += 1
                    logger.info("Grouped e-mail %s: skipped (EMAIL_ALLOWED_DOMAINS) for %s", kind, mask_email(address))
                    continue
                messages.append(message)
                addresses.append(message["to"][0])
        return messages, addresses

    def _send_batch(self, kind: str, chunk: List[dict], addresses: List[str]) -> List[int]:
        """Send one batch; return the indexes (in the chunk) of the messages not sent."""
        headers = {
            "Authorization": f"Bearer {self._composer.api_key}",
            "Content-Type": "application/json",
            "x-batch-validation": "permissive",
            "Idempotency-Key": f"em-{kind}-{uuid.uuid4()}",
        }
        reason = ""
        for attempt in (1, 2):
            try:
                response = requests.post(BATCH_URL, json=chunk, headers=headers, timeout=30)
            except requests.exceptions.RequestException as exc:
                reason = type(exc).__name__
            else:
                if response.status_code in (200, 201):
                    return self._refused_indexes(kind, response, addresses)
                reason = f"HTTP {response.status_code}"
                if response.status_code not in RETRYABLE_STATUS:
                    break
            if attempt == 1:
                time.sleep(RETRY_DELAY_SECONDS)

        logger.error("Grouped e-mail %s: batch of %d not sent (%s)", kind, len(chunk), reason)
        return list(range(len(chunk)))

    @staticmethod
    def _refused_indexes(kind: str, response, addresses: List[str]) -> List[int]:
        try:
            errors = (response.json() or {}).get("errors") or []
        except ValueError:
            return []
        refused = []
        for error in errors:
            index = error.get("index")
            if not isinstance(index, int) or not 0 <= index < len(addresses):
                continue
            refused.append(index)
            logger.error(
                "Grouped e-mail %s: refused for %s", kind, mask_email(_bare_address(addresses[index]))
            )
        return refused


def _bare_address(recipient: str) -> str:
    """'Toto Durand <toto@example.com>' -> 'toto@example.com'."""
    if "<" in recipient and recipient.endswith(">"):
        return recipient[recipient.rindex("<") + 1:-1]
    return recipient
