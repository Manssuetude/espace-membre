"""Masking of secrets and personal data before anything reaches the application logs."""
import re
from typing import Any

REDACTED = "[REDACTED]"

# Compared after lowercasing and stripping "_" and "-", so accessToken, access_token
# and ACCESS-TOKEN all match.
_SENSITIVE_KEYS = frozenset(
    {
        "accesstoken",
        "refreshtoken",
        "token",
        "authorization",
        "cookie",
        "setcookie",
        "password",
        "passwordhash",
        "secret",
        "otp",
        "code",
        "phone",
        "address",
        "bio",
        "city",
        "postalcode",
        "zipcode",
        "birthdate",
        "dateofbirth",
        "emergencycontact",
    }
)


_SECRET_PATHS = re.compile(r"(/calendar/feed/)[^/]+?(\.ics)?$")


def redact_path(path: str) -> str:
    """Hide secrets carried in a URL path (the calendar subscription token)."""
    return _SECRET_PATHS.sub(lambda m: f"{m.group(1)}{REDACTED}{m.group(2) or ''}", path)


def _is_sensitive(key: Any) -> bool:
    return isinstance(key, str) and key.lower().replace("_", "").replace("-", "") in _SENSITIVE_KEYS


def redact(value: Any) -> Any:
    """Return a copy of a JSON-like value with sensitive fields masked. Never mutates its input."""
    if isinstance(value, dict):
        return {k: REDACTED if _is_sensitive(k) else redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value
