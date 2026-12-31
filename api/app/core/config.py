from pydantic_settings import BaseSettings
from pydantic import Field, field_validator, model_validator
from typing import List, Union
from urllib.parse import quote_plus
import secrets

from app.core.connection_guard import check_database_url


class Settings(BaseSettings):
    # Environment
    ENVIRONMENT: str = "development"  # "development" or "production"
    
    # Database - Supabase (production)
    DB_USER: str = "postgres"
    DB_PASSWORD: str = ""
    SUPABASE_HOST: str = ""
    DB_PORT: int = 5432
    DB_NAME: str = "postgres"
    
    # Database - Local (development)
    LOCAL_DB_HOST: str = "localhost"
    LOCAL_DB_USER: str = "postgres"
    LOCAL_DB_PASSWORD: str = ""
    LOCAL_DB_PORT: int = 5432
    LOCAL_DB_NAME: str = "manssu_local"
    
    # Optional full URL (EM-065, EM-066): when set, it replaces the URL built from the
    # variables above. New Vercel project: em_api on the transaction pooler (port 6543).
    # Checked at startup by app/core/connection_guard.py.
    EXPLICIT_DATABASE_URL: str = Field("", validation_alias="DATABASE_URL")

    @model_validator(mode="after")
    def refuse_dangerous_database_url(self):
        check_database_url(self.ENVIRONMENT, self.EXPLICIT_DATABASE_URL)
        return self

    @property
    def DATABASE_URL(self) -> str:
        """DATABASE_URL when set, otherwise built from components:
        local database in development, Supabase in production.
        """
        if self.EXPLICIT_DATABASE_URL:
            return self.EXPLICIT_DATABASE_URL
        if self.ENVIRONMENT.lower() == "development":
            # Use local database
            user = quote_plus(self.LOCAL_DB_USER)
            password = quote_plus(self.LOCAL_DB_PASSWORD)
            return f"postgresql://{user}:{password}@{self.LOCAL_DB_HOST}:{self.LOCAL_DB_PORT}/{self.LOCAL_DB_NAME}"
        else:
            # Use Supabase database
            user = quote_plus(self.DB_USER)
            password = quote_plus(self.DB_PASSWORD)
            return f"postgresql://{user}:{password}@{self.SUPABASE_HOST}:{self.DB_PORT}/{self.DB_NAME}"
    
    # JWT
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080  # 7 days (7 * 24 * 60 = 10080 minutes)

    # Member sessions (EM-008): a JWT is valid only while its session (public.member_sessions,
    # claim "sid") is open. A session ends at the JWT expiry, on logout, on suspension, or
    # after SESSION_IDLE_TIMEOUT_MINUTES without activity (24 h, as bureau.login_sessions).
    SESSION_IDLE_TIMEOUT_MINUTES: int = 1440
    # last_seen_at is written at most once per interval, not on every request.
    SESSION_TOUCH_INTERVAL_MINUTES: int = 5
    # Sessions ended for longer than this are deleted by the daily cron.
    SESSION_RETENTION_DAYS: int = 30
    
    # OTP
    OTP_EXPIRY_MINUTES: int = 10
    OTP_LENGTH: int = 6
    
    # Email (for OTP sending) - MailerSend
    MAILERSEND_API_KEY: str = ""
    MAILERSEND_FROM_EMAIL: str = "contact@pumpyfamilylife.com"
    MAILERSEND_FROM_NAME: str = "Manssuétude"
    
    # Resend Email Configuration
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = "noreply@manssuetude.com"
    RESEND_FROM_NAME: str = "Manssuétude"
    # Outside production only (EM-012, app/core/email_allowlist.py): comma-separated domains;
    # when set, mail to any other domain is skipped. Never read in production.
    EMAIL_ALLOWED_DOMAINS: str = ""
    
    # CORS - can be comma-separated string or list
    # Supports localhost and local network IPs (192.168.x.x, 10.x.x.x, 172.16-31.x.x)
    # Default only: the CORS_ORIGINS variable (Vercel, .env) replaces it entirely.
    # Production front is membres.manssuetude.com (membre.manssuetude.com redirects to it).
    CORS_ORIGINS: Union[str, List[str]] = (
        "http://localhost:5173,http://localhost:3000,"
        "https://membres.manssuetude.com,https://dev.membre.manssuetude.com"
    )
    CORS_ALLOW_LOCAL_NETWORK: bool = True  # Allow local network IPs (192.168.x.x, etc.)
    
    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v
    
    # File Upload
    MAX_UPLOAD_SIZE: int = 10485760  # 10MB
    UPLOAD_DIR: str = "./uploads"
    
    # Cloudflare R2 Storage
    USE_R2: bool = True
    CLOUDFLARE_TOKEN_VALUE: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    R2_ENDPOINT_URL: str = ""
    R2_BUCKET_NAME: str = ""
    R2_PUBLIC_BASE_URL: str = ""
    R2_SIGNED_URL_EXPIRATION: int = 3600
    
    # Google Places API (optional)
    GOOGLE_PLACES_API_KEY: str = ""
    
    # Frontend URL for invite links
    FRONTEND_BASE_URL: str = "http://localhost:8080"

    # Secret used to authenticate Vercel Cron requests (awards vote reminder)
    CRON_SECRET: str = ""

    # Automatic Awards e-mails of the cron (teasing, openings, J-1 reminder). Off by default:
    # the Espace Bureau runs the Awards calendar and sends them (EB-036). The manual sends of the
    # v1 admin are not affected.
    AWARDS_CRON_EMAILS_ENABLED: bool = False
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        # A configuration error never echoes the values (database password, keys).
        hide_input_in_errors = True


# Generate a secret key if not provided
def get_secret_key() -> str:
    """Generate a secure secret key for JWT if not set in environment"""
    settings = Settings()
    if not settings.SECRET_KEY:
        return secrets.token_urlsafe(32)
    return settings.SECRET_KEY


settings = Settings()

# Override SECRET_KEY if not set
if not settings.SECRET_KEY:
    settings.SECRET_KEY = get_secret_key()
