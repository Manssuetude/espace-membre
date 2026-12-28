from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
import hashlib
import hmac
import secrets
import string
from app.core.config import settings

# Password hashing context (for future use if needed)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash"""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash a password"""
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a JWT access token.
    
    Args:
        data: Dictionary containing user data (typically user ID and email)
        expires_delta: Optional custom expiration time
    
    Returns:
        Encoded JWT token string
    """
    to_encode = data.copy()
    
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({"exp": expire, "iat": datetime.utcnow()})
    
    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM
    )
    
    return encoded_jwt


def verify_token(token: str) -> Optional[dict]:
    """
    Verify and decode a JWT token.
    
    Args:
        token: JWT token string
    
    Returns:
        Decoded token payload if valid, None otherwise
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM]
        )
        return payload
    except JWTError:
        return None


def generate_otp(length: int = None) -> str:
    """
    Generate a random OTP code.
    
    Args:
        length: Length of OTP (defaults to OTP_LENGTH from settings)
    
    Returns:
        Random numeric string
    """
    if length is None:
        length = settings.OTP_LENGTH
    
    return ''.join(secrets.choice(string.digits) for _ in range(length))


def get_otp_expiry() -> datetime:
    """
    Get the expiration datetime for an OTP.
    
    Returns:
        Datetime when OTP will expire
    """
    return datetime.utcnow() + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)



def hash_otp(email: str, code: str) -> str:
    """HMAC-SHA256 of a login code, bound to its address (EM-007).

    The key is derived from SECRET_KEY with a label of its own, so no extra secret is
    needed and the JWT signing key is never used as is. Only this hash is stored.
    """
    key = hmac.new(settings.SECRET_KEY.encode(), b"manssu-otp-hmac-v1", hashlib.sha256).digest()
    return hmac.new(key, f"{email}\n{code}".encode(), hashlib.sha256).hexdigest()


def otp_matches(email: str, code: str, code_hash: Optional[str]) -> bool:
    """Constant-time check of a code against a stored hash; a row without hash never matches."""
    if not code_hash:
        return False
    return hmac.compare_digest(hash_otp(email, code), code_hash)
