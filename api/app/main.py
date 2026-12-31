import os
import logging
import time
import uuid
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Request, status, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.config import settings
from app.core.log_privacy import MaskingFormatter, install_log_masking
from app.core.security_headers import SecurityHeadersMiddleware
from app.dependencies import block_guests

# Every handler masks e-mails and tokens (EM-007, app/core/log_privacy.py).
# Console logs are captured by Vercel's function logs in production.
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(MaskingFormatter(
    '%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
))

root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)
root_logger.addHandler(console_handler)

# File logging only outside Vercel: its filesystem is read-only/ephemeral,
# so writing to logs/ would fail there. Useful for local dev debugging.
if not os.environ.get("VERCEL"):
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"app_{datetime.now().strftime('%Y%m%d')}.log"
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(MaskingFormatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    ))
    root_logger.addHandler(file_handler)

# Handlers the app did not create (uvicorn, the Vercel runtime, lastResort) mask too.
install_log_masking()

logger = logging.getLogger(__name__)

# Import routers
from app.api.v1 import attendance, auth, users, sessions, themes, resources, polls, feedbacks, locations, dashboard, invites, activity_templates, questionnaires, commissions, library, awards, user_awards, health, notifications

# On Vercel (EM-066), the API is the "api" service of the espace-membre project: the
# rewrite /api/(.*) passes the full path, /api prefix included. Every route lives under
# /api, the interactive docs too (hidden in production).
API_PREFIX = "/api"
is_production = settings.ENVIRONMENT.lower() == "production"

app = FastAPI(
    title="MANSSU API",
    description="Backend API for MANSSU platform",
    version="1.0.0",
    docs_url=None if is_production else f"{API_PREFIX}/docs",
    redoc_url=None if is_production else f"{API_PREFIX}/redoc",
    openapi_url=None if is_production else f"{API_PREFIX}/openapi.json",
)


class LoggingMiddleware(BaseHTTPMiddleware):
    """One line per request: id, method, route, status and duration (EM-007).

    Never logs bodies, headers (Authorization, Cookie), query strings or the client IP.
    The route template (/api/v1/invites/validate/{code}) is logged instead of the real
    path, so ids and invite codes stay out of the logs too.
    """

    async def dispatch(self, request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "[%s] %s %s -> 500 (%.0f ms)",
                request_id, request.method, _route_of(request), (time.perf_counter() - start) * 1000,
            )
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"success": False, "message": "Internal server error", "request_id": request_id},
                headers={"X-Request-ID": request_id},
            )
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "[%s] %s %s -> %s (%.0f ms)",
            request_id, request.method, _route_of(request), response.status_code,
            (time.perf_counter() - start) * 1000,
        )
        return response


def _route_of(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", None) or request.url.path


# CORS Configuration - MUST be added FIRST (innermost) to handle OPTIONS before route matching
# Custom CORS origin validator to allow local network IPs
def is_origin_allowed(origin: str) -> bool:
    """Check if origin is allowed, including local network IPs"""
    if not origin:
        return False
    
    # Check exact matches first
    if origin in settings.CORS_ORIGINS:
        return True
    
    # If local network IPs are allowed, check for localhost/local network patterns
    if settings.CORS_ALLOW_LOCAL_NETWORK:
        # Extract port and protocol from origin
        try:
            from urllib.parse import urlparse
            parsed = urlparse(origin)
            port = parsed.port or (443 if parsed.scheme == 'https' else 80)
            
            # Check if it's a local network IP (192.168.x.x, 10.x.x.x, 172.16-31.x.x, 127.x.x.x)
            host = parsed.hostname or ""
            if host:
                # Check if any allowed origin has the same port and is localhost
                for allowed in settings.CORS_ORIGINS:
                    allowed_parsed = urlparse(allowed)
                    allowed_port = allowed_parsed.port or (443 if allowed_parsed.scheme == 'https' else 80)
                    allowed_host = allowed_parsed.hostname or ""
                    
                    # If allowed origin is localhost and ports match, allow local network IPs
                    if allowed_host in ["localhost", "127.0.0.1"] and port == allowed_port:
                        # Allow local network IPs
                        if (host.startswith("192.168.") or 
                            host.startswith("10.") or 
                            host.startswith("172.16.") or 
                            host.startswith("172.17.") or
                            host.startswith("172.18.") or
                            host.startswith("172.19.") or
                            host.startswith("172.20.") or
                            host.startswith("172.21.") or
                            host.startswith("172.22.") or
                            host.startswith("172.23.") or
                            host.startswith("172.24.") or
                            host.startswith("172.25.") or
                            host.startswith("172.26.") or
                            host.startswith("172.27.") or
                            host.startswith("172.28.") or
                            host.startswith("172.29.") or
                            host.startswith("172.30.") or
                            host.startswith("172.31.") or
                            host.startswith("127.")):
                            return True
        except Exception:
            pass
    
    return False

# Custom CORS middleware wrapper
from starlette.middleware.cors import CORSMiddleware as BaseCORSMiddleware

class CustomCORSMiddleware(BaseCORSMiddleware):
    def is_allowed_origin(self, origin: str) -> bool:
        """Override to use custom origin validation"""
        return is_origin_allowed(origin)

logger.info(f"Configuring CORS with origins: {settings.CORS_ORIGINS}")
logger.info(f"Local network IPs allowed: {settings.CORS_ALLOW_LOCAL_NETWORK}")

# Build CORS origins list - ensure it's a list
cors_origins = list(settings.CORS_ORIGINS) if isinstance(settings.CORS_ORIGINS, list) else [settings.CORS_ORIGINS]

# Add production API domain to allowed origins if not already present
if "https://apis.manssuetude.com" not in cors_origins:
    cors_origins.append("https://apis.manssuetude.com")

# If local network is allowed, use regex pattern for local network IPs + explicit origins
# Otherwise, just use explicit origins
if settings.CORS_ALLOW_LOCAL_NETWORK:
    # Use regex to allow both explicit origins and local network IPs
    # Escape dots in domain names for regex
    explicit_origins_regex = "|".join([origin.replace(".", r"\.").replace(":", r"\:") for origin in cors_origins])
    local_network_regex = rf"https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2[0-9]|3[0-1])\.\d+\.\d+):(5173|3000)|{explicit_origins_regex}"
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=local_network_regex,
        allow_credentials=True,
        allow_methods=["*"],  # This includes OPTIONS
        allow_headers=["*"],
        expose_headers=["*"],
    )
else:
    # Use explicit origins only
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],  # This includes OPTIONS
        allow_headers=["*"],
        expose_headers=["*"],
    )

# Logging middleware added last, so it is the outermost one and times every request
app.add_middleware(LoggingMiddleware)

# Security headers (EM-008) outside everything, so errors and preflights carry them too.
app.add_middleware(SecurityHeadersMiddleware)

# Include routers
# Guests only reach auth, their own profile (/users/me), their invited sessions and invite validation.
# Every other domain is closed to them.
members_only = [Depends(block_guests)]

# Health: /api/health for monitoring, /api/v1/health per the conventions (same as the EB).
app.include_router(health.router, prefix=API_PREFIX)
app.include_router(health.router, prefix=f"{API_PREFIX}/v1")
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(users.router, prefix="/api/v1/users", tags=["Users"])
app.include_router(sessions.router, prefix="/api/v1/sessions", tags=["Sessions"])
app.include_router(themes.router, prefix="/api/v1/themes", tags=["Themes"], dependencies=members_only)
app.include_router(resources.router, prefix="/api/v1/resources", tags=["Resources"], dependencies=members_only)
app.include_router(polls.router, prefix="/api/v1/polls", tags=["Polls"], dependencies=members_only)
app.include_router(feedbacks.router, prefix="/api/v1/feedbacks", tags=["Feedbacks"], dependencies=members_only)
app.include_router(locations.router, prefix="/api/v1/locations", tags=["Locations"], dependencies=members_only)
app.include_router(dashboard.router, prefix="/api/v1/dashboard", tags=["Dashboard"], dependencies=members_only)
app.include_router(invites.router, prefix="/api/v1/invites", tags=["Invites"])
# EM-017: guests registered to the session scan too.
app.include_router(attendance.router, prefix="/api/v1/attendance", tags=["Attendance"])
app.include_router(activity_templates.router, prefix="/api/v1/activity-templates", tags=["Activity Templates"], dependencies=members_only)
app.include_router(questionnaires.router, prefix="/api/v1/questionnaires", tags=["Questionnaires"], dependencies=members_only)
app.include_router(commissions.router, prefix="/api/v1/commissions", tags=["Commissions"], dependencies=members_only)
app.include_router(library.router, prefix="/api/v1/library", tags=["Library"], dependencies=members_only)
app.include_router(awards.router, prefix="/api/v1/awards", tags=["Awards"], dependencies=members_only)
app.include_router(user_awards.router, prefix="/api/v1/award-wins", tags=["Award Wins"], dependencies=members_only)
app.include_router(notifications.router, prefix="/api/v1/notifications", tags=["Notifications"], dependencies=members_only)


# Root endpoint
@app.get("/")
async def root():
    return {
        "message": "MANSSU API",
        "version": "1.0.0",
        "status": "running"
    }

# Health check endpoint
@app.get("/health")
async def health_check():
    return {"status": "healthy"}


# Again, once every module is imported: a logger that got its own handler on import masks too.
install_log_masking()
