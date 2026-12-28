"""Guard against Alembic writing to the production database (COM-002).

A developer's local .env must point to the dev database, but a mistake is one
`alembic upgrade head` away from changing production. alembic/env.py calls
check_migration_allowed() before connecting: when the connection targets the
production Supabase project, every command that is not known to be read-only
(upgrade, downgrade, stamp, or a programmatic call whose command is unknown) is
refused, unless ALLOW_PROD_MIGRATION=oui is set. Only Wilfried sets it, on
release day (README, section « Migrations »).

The module only depends on SQLAlchemy's URL parser, so it can be tested without
a database or a .env file.
"""
from collections.abc import Mapping

from sqlalchemy.engine import make_url

# Supabase project ref of the production database. Pooler connections carry it in
# the user name (postgres.<ref>), direct connections in the host (db.<ref>.supabase.co).
PROD_PROJECT_REF = "rbfjefhqlmujqxcogufu"

OVERRIDE_VARIABLE = "ALLOW_PROD_MIGRATION"
OVERRIDE_VALUE = "oui"

# Alembic commands that run env.py without writing to the database. Anything else,
# including None (Alembic called from Python, without a command line), counts as a write.
READ_ONLY_COMMANDS = frozenset({"current", "check", "revision", "history", "heads", "show", "branches"})


# Role the API connects with (EM-065). It has no DDL right: migrations run as postgres.
API_ROLE = "em_api"


class ProdMigrationRefused(RuntimeError):
    """Raised when an Alembic write command targets production without the override."""


class ApiRoleMigrationRefused(RuntimeError):
    """Raised when an Alembic write command would run with the API role (em_api)."""


def targets_production(database_url: str) -> bool:
    url = make_url(database_url)
    return any(PROD_PROJECT_REF in (part or "").lower() for part in (url.host, url.username))


def check_migration_allowed(command: str | None, database_url: str, environ: Mapping[str, str]) -> None:
    if command in READ_ONLY_COMMANDS:
        return
    if not targets_production(database_url):
        return
    if environ.get(OVERRIDE_VARIABLE, "").strip().lower() == OVERRIDE_VALUE:
        return
    raise ProdMigrationRefused(
        f"Refus : « alembic {command or '(appel Python)'} » vise la base de PRODUCTION. "
        "Le .env d'un développeur doit pointer sur la base de dev. "
        "Les migrations de prod sont appliquées par Wilfried le jour de la mise en production, "
        f"avec {OVERRIDE_VARIABLE}={OVERRIDE_VALUE} (README, section « Migrations »)."
    )


def check_migration_role(command: str | None, database_url: str) -> None:
    """Refuse write commands connected as em_api (EM-065): it cannot change the schema,
    and a migration that half-fails on a missing right is worse than a clear refusal."""
    if command in READ_ONLY_COMMANDS:
        return
    username = (make_url(database_url).username or "").split(".", 1)[0].lower()
    if username == API_ROLE:
        raise ApiRoleMigrationRefused(
            f"Refus : « alembic {command or '(appel Python)'} » est connecté avec {API_ROLE}. "
            "Les migrations se lancent avec postgres (README, section « Migrations »)."
        )
