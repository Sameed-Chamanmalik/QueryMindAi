"""
QueryMind AI - Database Setup
SQLAlchemy engine, session, and base model configuration.
"""
import logging
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from sqlalchemy.pool import StaticPool

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class Base(DeclarativeBase):
    pass


# SQLite-specific: enforce foreign keys and WAL mode for concurrency
def _set_sqlite_pragmas(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


# Build engine — optimised for SQLite in development
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
    echo=settings.debug,
)

if settings.database_url.startswith("sqlite"):
    event.listen(engine, "connect", _set_sqlite_pragmas)

# Read-only engine for executing user-generated SQL safely
_ro_url = settings.database_url  # SQLite doesn't support read-only mode natively
if settings.database_url == "sqlite:///:memory:":
    read_only_engine = engine
else:
    read_only_engine = create_engine(
        _ro_url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    if settings.database_url.startswith("sqlite"):
        event.listen(read_only_engine, "connect", _set_sqlite_pragmas)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """FastAPI dependency — yields a DB session and closes it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables defined in models."""
    # Import models so SQLAlchemy registers them before create_all
    from app.models import orm_models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created/verified.")
