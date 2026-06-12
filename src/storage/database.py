"""SQLAlchemy database setup and session management."""

from __future__ import annotations

from pathlib import Path

from loguru import logger
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from src.config import get_config, PROJECT_ROOT

# ── Engine ───────────────────────────────────────────────────────────────────

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _get_db_path() -> Path:
    """Resolve the database file path from config."""
    cfg = get_config()
    url = cfg.database.url  # "sqlite+aiosqlite:///data/best_stocker.db"

    # Extract path from SQLite URL
    if "///" in url:
        db_path = url.split("///")[-1]
    else:
        db_path = "data/best_stocker.db"

    # Make relative paths absolute to project root
    path = Path(db_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path

    # Ensure directory exists
    path.parent.mkdir(parents=True, exist_ok=True)

    return path


def get_engine() -> Engine:
    """Return the singleton SQLAlchemy Engine (synchronous)."""
    global _engine
    if _engine is None:
        db_path = _get_db_path()
        db_url = f"sqlite:///{db_path}"

        _engine = create_engine(
            db_url,
            echo=False,
            connect_args={"check_same_thread": False},
        )

        # Enable WAL mode for better concurrent reads
        @event.listens_for(_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):  # noqa: ARG001
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        logger.info(f"Database engine created: {db_path}")
    return _engine


def get_session() -> Session:
    """Create a new synchronous SQLAlchemy session."""
    global _SessionLocal
    if _SessionLocal is None:
        engine = get_engine()
        _SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    return _SessionLocal()


def init_db() -> None:
    """Create all database tables if they don't exist."""
    from src.storage.models import Base  # Deferred import to avoid circular

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables initialized")


def close_db() -> None:
    """Close the database engine."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
        _engine = None
        _SessionLocal = None
        logger.info("Database connection closed")
