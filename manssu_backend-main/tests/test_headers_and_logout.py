"""EM-007: HTTP security headers, restricted CORS, and a logout that really ends the session."""
from datetime import datetime, timedelta

from jose import jwt

from app.core.config import settings
from app.core.security import create_access_token
from app.models.revoked_token import RevokedToken
from app.services.token_service import TokenService
from tests.conftest import make_user


# --- Security headers -------------------------------------------------------------------


def test_api_responses_carry_security_headers(client):
    response = client.get("/health")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert "max-age=" in response.headers["Strict-Transport-Security"]
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]


def test_error_responses_carry_security_headers_too(client):
    response = client.get("/api/v1/auth/me")  # no token

    assert response.status_code in (401, 403)
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_swagger_docs_keep_working_under_the_csp(client):
    """The strict API CSP would block the CDN scripts Swagger needs, so docs get a looser one."""
    response = client.get("/docs")

    assert response.status_code == 200
    assert "default-src 'none'" not in response.headers["Content-Security-Policy"]
    assert response.headers["X-Frame-Options"] == "DENY"


# --- CORS ---------------------------------------------------------------------------------


def preflight(client, headers: str, method: str = "POST"):
    return client.options(
        "/api/v1/auth/send-otp",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": headers,
        },
    )


def test_cors_allows_the_headers_the_app_uses(client):
    response = preflight(client, "authorization,content-type")

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_rejects_unexpected_headers(client):
    response = preflight(client, "x-something-else")

    assert response.status_code == 400


def test_cors_rejects_unexpected_methods(client):
    response = preflight(client, "content-type", method="TRACE")

    assert response.status_code == 400


# --- Logout ---------------------------------------------------------------------------------


def login_token(user) -> str:
    return create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_tokens_carry_a_unique_id():
    user_payload = {"sub": "1", "email": "a@b.fr"}
    first = jwt.get_unverified_claims(create_access_token(user_payload))
    second = jwt.get_unverified_claims(create_access_token(user_payload))

    assert first["jti"] and second["jti"] and first["jti"] != second["jti"]


def test_logout_revokes_the_token(client, db):
    user = make_user(db)
    token = login_token(user)
    assert client.get("/api/v1/auth/me", headers=bearer(token)).status_code == 200

    assert client.post("/api/v1/auth/logout", headers=bearer(token)).status_code == 200

    assert client.get("/api/v1/auth/me", headers=bearer(token)).status_code == 401


def test_logout_only_ends_that_session(client, db):
    user = make_user(db)
    laptop, phone = login_token(user), login_token(user)

    client.post("/api/v1/auth/logout", headers=bearer(laptop))

    assert client.get("/api/v1/auth/me", headers=bearer(laptop)).status_code == 401
    assert client.get("/api/v1/auth/me", headers=bearer(phone)).status_code == 200


def test_logging_out_twice_is_harmless(client, db):
    user = make_user(db)
    token = login_token(user)

    assert client.post("/api/v1/auth/logout", headers=bearer(token)).status_code == 200
    # Second call is rejected by the auth check, not by a server error
    assert client.post("/api/v1/auth/logout", headers=bearer(token)).status_code == 401


def test_tokens_issued_before_this_change_still_work(client, db):
    """Existing sessions carry no jti. They cannot be revoked but must not be locked out."""
    user = make_user(db)
    legacy = jwt.encode(
        {
            "sub": str(user.id),
            "email": user.email,
            "exp": datetime.utcnow() + timedelta(days=1),
            "iat": datetime.utcnow(),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    assert client.get("/api/v1/auth/me", headers=bearer(legacy)).status_code == 200


def test_expired_revocations_are_purged(db):
    service = TokenService(db)
    db.add(RevokedToken(jti="old", expires_at=datetime.utcnow() - timedelta(days=1)))
    db.add(RevokedToken(jti="live", expires_at=datetime.utcnow() + timedelta(days=1)))
    db.commit()

    service.purge_expired()

    remaining = {row.jti for row in db.query(RevokedToken).all()}
    assert remaining == {"live"}


def test_revoked_token_is_rejected_on_member_routes(client, db):
    user = make_user(db)
    token = login_token(user)
    assert client.get("/api/v1/themes", headers=bearer(token)).status_code == 200

    client.post("/api/v1/auth/logout", headers=bearer(token))

    assert client.get("/api/v1/themes", headers=bearer(token)).status_code == 401
