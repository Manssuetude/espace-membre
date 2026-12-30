"""Recipient filter outside production (EM-012).

EMAIL_ALLOWED_DOMAINS (for example "manssuetude.com,resend.dev"): when it is set, an
e-mail (grouped or single, OTP included) to an address outside these domains is not sent.
It is logged as skipped, with the masked address, and the caller goes on as if it had left:
a Preview can then send a real test without mailing the members of the dev database, nor
spending the Resend quota.

In production the variable is never read (guard on ENVIRONMENT): a value copied there by
mistake must never block the real members.

A domain matches exactly, case ignored: "manssuetude.com" lets dev@manssuetude.com through,
not dev@mail.manssuetude.com.
"""
from typing import Optional, Set

from app.core.config import settings


def allowed_domains() -> Optional[Set[str]]:
    """The allowed domains, or None when every address may receive mail."""
    if settings.ENVIRONMENT.strip().lower() == "production":
        return None
    raw = settings.EMAIL_ALLOWED_DOMAINS or ""
    domains = {d.strip().lower().lstrip("@") for d in raw.split(",") if d.strip()}
    return domains or None


def is_allowed_recipient(email: str) -> bool:
    domains = allowed_domains()
    if domains is None:
        return True
    _, _, domain = (email or "").strip().rpartition("@")
    return domain.lower().rstrip(">") in domains
