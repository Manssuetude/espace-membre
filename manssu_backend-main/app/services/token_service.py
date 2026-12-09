from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.revoked_token import RevokedToken


class TokenService:
    """Server side revocation of JWTs (logout).

    Tokens issued before revocation existed carry no jti: they cannot be revoked and
    simply expire on their own, they are never rejected."""

    def __init__(self, db: Session):
        self.db = db

    def is_revoked(self, jti: Optional[str]) -> bool:
        if not jti:
            return False
        return self.db.query(RevokedToken.jti).filter(RevokedToken.jti == jti).first() is not None

    def revoke(self, payload: Optional[dict]) -> None:
        """Revoke the token behind this decoded payload. Idempotent."""
        jti = (payload or {}).get("jti")
        if not jti:
            return
        if not self.is_revoked(jti):
            expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc).replace(tzinfo=None)
            self.db.add(RevokedToken(jti=jti, expires_at=expires_at))
            self.db.commit()
        self.purge_expired()

    def purge_expired(self) -> None:
        """Drop revocations whose token would be rejected as expired anyway."""
        self.db.query(RevokedToken).filter(RevokedToken.expires_at < datetime.utcnow()).delete()
        self.db.commit()
