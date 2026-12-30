import logging
from urllib.parse import urlsplit, urlunsplit
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
import app.core.audit_context  # noqa: F401  (EM-084: author, app and reason of every transaction)

logger = logging.getLogger(__name__)

# Log which database is being used
db_url = settings.DATABASE_URL
# Mask password in logs for security
parsed = urlsplit(db_url)
if parsed.password:
    netloc = f"{parsed.username}:***@{parsed.hostname}"
    if parsed.port:
        netloc += f":{parsed.port}"
    masked_url = urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))
else:
    masked_url = db_url

logger.info(f"🔌 Database connection: {settings.ENVIRONMENT.upper()} environment")
logger.info(f"   Using database: {masked_url}")

# Supabase transaction pooler (port 6543, new Vercel project, EM-066): each Vercel
# function opens a connection per request and gives it back at once. Hence no pool on
# the API side (NullPool), the pooler does it. psycopg2 never prepares statements on the
# server, which the transaction mode would not support: nothing to turn off.
TRANSACTION_POOLER_PORT = 6543
APPLICATION_NAME = "espace-membre-api"


def engine_options(database_url: str) -> dict:
    # hide_parameters (EM-007): a SQL error does not copy the parameters of the statement
    # ("[parameters: {'email_1': ...}]") into its message, hence not into the logs either.
    options = {"connect_args": {"application_name": APPLICATION_NAME}, "hide_parameters": True}
    if make_url(database_url).port == TRANSACTION_POOLER_PORT:
        options["poolclass"] = NullPool
    else:
        options.update(pool_pre_ping=True, pool_size=5, max_overflow=10)
    return options


engine = create_engine(settings.DATABASE_URL, **engine_options(settings.DATABASE_URL))

# Create SessionLocal class
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create Base class for models
Base = declarative_base()


def get_db():
    """
    Dependency function to get database session.
    Used with FastAPI's Depends().
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

