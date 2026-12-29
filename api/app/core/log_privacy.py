"""Keep personal data and secrets out of the logs (EM-007).

Every handler of the app formats its records with MaskingFormatter, so an e-mail
address, a JWT, a bearer token or a login code is masked even in a message or a
traceback that a developer forgot to clean up. Code should still not log such data
on purpose.

The text of an exception is masked too, on every line: a SQLAlchemy error copies
the statement and its parameters into its message ("[parameters: {'email_1': ...}]").
The engine is also created with hide_parameters=True (app/database.py), so those
parameters are not in the message at all; the masking here is the second barrier.

install_log_masking() adds MaskingFilter to the handlers that the app did not create
(uvicorn, the Vercel runtime, logging.lastResort): they keep their own format, but
the record they receive is already masked.
"""
import logging
import re

EMAIL_PATTERN = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
# A quoted value given to a key that names a secret: 'otp': '123456', code_1='AB12',
# "token": "...", password='...', as SQLAlchemy, a dict or a keyword argument writes it.
# The value must be quoted, so a source line of a traceback (token = create_token()) stays.
SECRET_KEY_PATTERN = re.compile(
    r"""(?i)(\b(?:otp|code|code_hash|token|access_token|refresh_token|secret|password|api_key)(?:_\d+)?['"]?\s*[:=]\s*)(['"])[^'"]*\2"""
)
# A login code on its own: six digits that are not part of a longer word or number.
OTP_PATTERN = re.compile(r"(?<![\w.:/-])\d{6}(?![\w.:/-])")


def mask_email(email: str) -> str:
    """toto@example.com -> t***@example.com"""
    return EMAIL_PATTERN.sub(r"\1***@\2", email or "")


def mask_sensitive(text: str) -> str:
    if not text:
        return text
    text = BEARER_PATTERN.sub("Bearer <JWT>", text)
    text = JWT_PATTERN.sub("<JWT>", text)
    text = SECRET_KEY_PATTERN.sub(r"\1\2***\2", text)
    text = OTP_PATTERN.sub("******", text)
    return EMAIL_PATTERN.sub(r"\1***@\2", text)


class MaskingFormatter(logging.Formatter):
    """A Formatter whose whole output (message, arguments, traceback, stack) is masked."""

    def formatException(self, ei) -> str:
        return mask_sensitive(super().formatException(ei))

    def formatStack(self, stack_info: str) -> str:
        return mask_sensitive(super().formatStack(stack_info))

    def format(self, record: logging.LogRecord) -> str:
        return mask_sensitive(super().format(record))


_EXCEPTION_FORMATTER = logging.Formatter()


class MaskingFilter(logging.Filter):
    """Masks a record before any handler formats it.

    The message is rendered and masked; the traceback is rendered once, masked, and
    kept in exc_text (a Formatter uses exc_text when it is set), so even a handler
    with a plain Formatter writes no address, token or code.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if getattr(record, "_masked", False):
            return True
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001: a broken log call must not break the app
            message = str(record.msg)
        record.msg = mask_sensitive(message)
        record.args = None
        if record.exc_info and not record.exc_text:
            record.exc_text = _EXCEPTION_FORMATTER.formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = mask_sensitive(record.exc_text)
        if record.stack_info:
            record.stack_info = mask_sensitive(record.stack_info)
        record._masked = True
        return True


def _add_filter(handler: logging.Handler) -> None:
    if not any(isinstance(f, MaskingFilter) for f in handler.filters):
        handler.addFilter(MaskingFilter())


def install_log_masking() -> None:
    """Adds MaskingFilter to every handler known now: the root's, each logger's, lastResort."""
    loggers = [logging.getLogger()] + [
        logger for logger in logging.Logger.manager.loggerDict.values() if isinstance(logger, logging.Logger)
    ]
    for logger in loggers:
        for handler in logger.handlers:
            _add_filter(handler)
    if logging.lastResort is not None:
        _add_filter(logging.lastResort)
