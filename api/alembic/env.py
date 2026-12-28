from logging.config import fileConfig
from sqlalchemy import engine_from_config
from sqlalchemy import pool
from alembic import context
import os
import sys

# Add the parent directory to the path so we can import app
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Import app settings
from app.core.config import settings
from app.core.migration_guard import check_migration_allowed, check_migration_role
from app.database import Base

# Import all models so Alembic can detect them
from app.models import *  # noqa
import app.models.questionnaire  # noqa: F401  (not re-exported by app.models)

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set the SQLAlchemy URL from settings
# "%" is escaped as "%%" because configparser (used by alembic.Config) treats "%"
# as interpolation syntax, and the URL-encoded password can contain "%" (e.g. "%40" for "@").
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL.replace("%", "%%"))

# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = Base.metadata

# The database also holds the Espace Bureau schemas (bureau, tresorerie), managed by
# the EB repository's own SQL migration, and on Supabase the platform schemas (auth,
# storage, realtime...). Alembic only manages public: without this filter an
# autogenerate would propose dropping every table of the other schemas (COM-002).
MANAGED_SCHEMAS = {None, "public"}  # None is how Alembic names the default schema


def include_name(name, type_, parent_names):
    if type_ == "schema":
        return name in MANAGED_SCHEMAS
    return True


def command_name():
    """Name of the Alembic command being run (upgrade, check...), or None when Alembic
    is called from Python rather than from the command line."""
    cmd = getattr(config.cmd_opts, "cmd", None)
    return cmd[0].__name__ if cmd else None


# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=include_name,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    # Refuses upgrade/downgrade/stamp on the production database before connecting,
    # unless ALLOW_PROD_MIGRATION=oui (COM-002, app/core/migration_guard.py).
    check_migration_allowed(command_name(), settings.DATABASE_URL, os.environ)
    # Migrations run as postgres, never as the API role em_api (EM-065).
    check_migration_role(command_name(), settings.DATABASE_URL)

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=include_name,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

