from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
import hashlib
import uuid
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
    
    to_encode.update({"exp": expire, "iat": datetime.utcnow(), "jti": uuid.uuid4().hex})
    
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


def hash_otp(email: str, code: str) -> str:
    """Keyed hash of an OTP, bound to the email it was issued for.

    A plain hash of a 6 digit code would be reversible in milliseconds, so the key
    (SECRET_KEY) is what keeps a leaked table from revealing live codes."""
    message = f"{email.lower()}:{code}".encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()


def otp_matches(email: str, code: str, stored_hash: str) -> bool:
    """Constant time comparison of a submitted code against a stored hash."""
    return hmac.compare_digest(hash_otp(email, code), stored_hash)


def get_otp_expiry() -> datetime:
    """
    Get the expiration datetime for an OTP.
    
    Returns:
        Datetime when OTP will expire
    """
    return datetime.utcnow() + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)

