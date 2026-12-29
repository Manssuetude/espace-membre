"""Startup guard on the database connection of the API (EM-065).

DATABASE_URL is optional. When it is set (new Vercel project, EM-066), it replaces
the URL built from DB_* / LOCAL_DB_*. With ENVIRONMENT=development, the API refuses
to start if that URL:
- connects with any role other than em_api (or em_api.<ref>): postgres is kept for
  migrations, eb_api is the role of the Espace Bureau (EM-065: on Vercel the API once
  started with eb_api and failed on "permission denied for table otps");
- targets the production Supabase project.

In production, postgres is still accepted while the v1 runs with it. The local
database (LOCAL_DB_*, no DATABASE_URL) is not concerned: local Postgres and the CI
use the postgres user. Error messages never contain the URL.

Depends only on SQLAlchemy's URL parser, so it is tested without a database.
"""
from sqlalchemy.engine import make_url

from app.core.migration_guard import PROD_PROJECT_REF

API_ROLE = "em_api"


class DatabaseUrlRefused(ValueError):
    """Raised at startup when DATABASE_URL is not allowed for this environment."""


def database_user(database_url: str) -> str:
    """User name of a URL, without the Supabase pooler suffix (em_api.<ref> -> em_api)."""
    try:
        username = make_url(database_url).username or ""
    except Exception as exc:  # noqa: BLE001: the message must never contain the URL
        raise DatabaseUrlRefused("Démarrage refusé : DATABASE_URL n'est pas une URL de base valide.") from exc
    return username.split(".", 1)[0].lower()


def check_database_url(environment: str, database_url: str) -> None:
    if not database_url or environment.lower() != "development":
        return
    if PROD_PROJECT_REF in database_url.lower():
        raise DatabaseUrlRefused(
            "Démarrage refusé : ENVIRONMENT=development et DATABASE_URL vise le projet Supabase de production."
        )
    if database_user(database_url) != API_ROLE:
        raise DatabaseUrlRefused(
            f"Démarrage refusé : l'API se connecte avec {API_ROLE}, jamais avec un autre rôle "
            "(postgres est réservé aux migrations, eb_api est le rôle de l'Espace Bureau)."
        )
