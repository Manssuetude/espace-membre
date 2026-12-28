"""Keep personal data and secrets out of the logs (EM-007).

Every handler of the app formats its records with MaskingFormatter, so an e-mail
address, a JWT or a bearer token is masked even in a message or a traceback that
a developer forgot to clean up. Code should still not log such data on purpose.
"""
import logging
import re

EMAIL_PATTERN = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")


def mask_email(email: str) -> str:
    """toto@example.com -> t***@example.com"""
    return EMAIL_PATTERN.sub(r"\1***@\2", email or "")


def mask_sensitive(text: str) -> str:
    text = BEARER_PATTERN.sub("Bearer <JWT>", text)
    text = JWT_PATTERN.sub("<JWT>", text)
    return EMAIL_PATTERN.sub(r"\1***@\2", text)


class MaskingFormatter(logging.Formatter):
    """A Formatter whose whole output (message, arguments, traceback) is masked."""

    def format(self, record: logging.LogRecord) -> str:
        return mask_sensitive(super().format(record))
