"""Login codes (EM-007): hashed storage, attempt limit, lock and request limit.

- Only an HMAC of the code is stored (otps.code_hash); otps.code stays empty.
- 5 wrong codes: the code is invalidated and the address is locked for 15 minutes
  (no verification, no new code).
- At most 5 codes per address and per hour.
- Rows older than 24 hours are deleted for the address at each request, so the table
  does not keep mistyped addresses.

The caller decides whether to send the code by e-mail: an unknown address gets a row
too (with a code nobody receives), so limits and locks behave the same for every address.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import generate_otp, get_otp_expiry, hash_otp, otp_matches
from app.models.otp import OTP

MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION = timedelta(minutes=15)
MAX_REQUESTS_PER_HOUR = 5
RETENTION = timedelta(hours=24)


class OTPService:
    def __init__(self, db: Session):
        self.db = db

    def is_locked(self, email: str) -> bool:
        return self.db.query(OTP.id).filter(
            OTP.email == email,
            OTP.locked_until > datetime.now(timezone.utc),
        ).first() is not None

    def issue(self, email: str) -> Optional[str]:
        """Create a code for this address and return it, or None when the address is
        locked or over the hourly limit (nothing is written then)."""
        now = datetime.utcnow()
        self.db.query(OTP).filter(OTP.email == email, OTP.created_at < now - RETENTION).delete(
            synchronize_session=False
        )
        recent = self.db.query(func.count(OTP.id)).filter(
            OTP.email == email, OTP.created_at >= now - timedelta(hours=1)
        ).scalar()
        if self.is_locked(email) or recent >= MAX_REQUESTS_PER_HOUR:
            self.db.commit()
            return None

        self.db.query(OTP).filter(OTP.email == email, OTP.used == False).update(  # noqa: E712
            {"used": True}, synchronize_session=False
        )
        code = generate_otp()
        self.db.add(OTP(
            email=email,
            code=None,
            code_hash=hash_otp(email, code),
            expires_at=get_otp_expiry(),
            created_at=now,
        ))
        self.db.commit()
        return code

    def verify(self, email: str, code: str) -> bool:
        """True if the code is the address's current one. A wrong code counts as an
        attempt; the 5th wrong one invalidates the code and locks the address."""
        if self.is_locked(email):
            return False
        otp = self.db.query(OTP).filter(
            OTP.email == email,
            OTP.used == False,  # noqa: E712
            OTP.expires_at > datetime.utcnow(),
            OTP.code_hash.isnot(None),
        ).order_by(OTP.created_at.desc()).first()
        if not otp:
            return False

        if otp_matches(email, code, otp.code_hash):
            otp.used = True
            self.db.commit()
            return True

        otp.attempts = (otp.attempts or 0) + 1
        if otp.attempts >= MAX_FAILED_ATTEMPTS:
            otp.used = True
            otp.locked_until = datetime.now(timezone.utc) + LOCK_DURATION
        self.db.commit()
        return False
