"""Engine, sessions and database initialisation.

No Streamlit imports here: the frontend calls init_db() once (see app.py).

Works with SQLite (default, data/trackit.db) and Postgres (set TRACKIT_DB_URL or
[database] url, and install psycopg). Dialect-specific bits:
- SQLite: foreign keys must be switched on per connection (PRAGMA); threads share
  connections (check_same_thread=False); in-memory databases use one connection.
- Postgres: foreign keys are always on; hosted servers (Neon, Supabase) close idle
  connections, so connections are checked before use (pool_pre_ping) and recycled.
- Everywhere: datetimes are stored as naive UTC (models.UTCDateTime), JSON columns use
  SQLAlchemy's generic JSON type, and the partial unique index has a version per dialect.
"""
from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from config import DB_PATH, DB_URL_ENV_VAR, read_secrets

# Unbound factory; get_session() binds it to an engine per call.
# expire_on_commit=False lets callers keep using returned objects after commit.
SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def normalize_url(url: str) -> str:
    """Hosted Postgres providers hand out postgres:// or postgresql:// URLs, which SQLAlchemy
    maps to the psycopg2 driver. This project uses psycopg 3, so name it explicitly."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def get_database_url() -> str:
    """TRACKIT_DB_URL (environment), else [database] url in secrets, else the SQLite file in data/."""
    from_secrets = str((read_secrets().get("database") or {}).get("url") or "").strip()
    url = os.environ.get(DB_URL_ENV_VAR) or from_secrets or f"sqlite:///{DB_PATH.as_posix()}"
    return normalize_url(url)


def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def get_engine(url: str | None = None) -> Engine:
    """Create a new engine for `url` (default: get_database_url()).

    SQLite gets foreign keys switched on for every connection. An in-memory
    database uses a single shared connection so all sessions see the same tables.
    """
    url = normalize_url(url or get_database_url())
    parsed = make_url(url)
    kwargs: dict = {}

    if parsed.get_backend_name() != "sqlite":
        # Server databases: drop dead connections instead of failing the next query.
        kwargs.update(pool_pre_ping=True, pool_recycle=300)
    else:
        kwargs["connect_args"] = {"check_same_thread": False}  # Streamlit uses threads
        database = parsed.database
        if not database or database == ":memory:":
            kwargs["poolclass"] = StaticPool
        else:
            Path(database).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(url, **kwargs)
    if parsed.get_backend_name() == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


@lru_cache(maxsize=1)
def default_engine() -> Engine:
    """The app-wide engine, created on first use."""
    return get_engine()


@contextmanager
def get_session(engine: Engine | None = None) -> Iterator[Session]:
    """Session that commits on success and rolls back on any error."""
    session = SessionLocal(bind=engine or default_engine())
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(engine: Engine | None = None) -> dict[str, int]:
    """Upgrade old tables, create missing ones and seed reference data.
    Safe to run repeatedly.

    Also deletes expired "remember me" tokens.

    Returns the seed summary (rows inserted per table).
    """
    # Local imports keep `import backend.db` cheap and avoid import cycles.
    from backend.migrate import ensure_indexes, migrate
    from backend.models import Base
    from backend.seed import seed_all

    engine = engine or default_engine()
    migrate(engine)  # may drop empty, outdated tables so create_all rebuilds them
    Base.metadata.create_all(engine)
    ensure_indexes(engine)  # indexes added to tables that already existed
    with get_session(engine) as session:
        summary = seed_all(session)
    from backend.auth_service import purge_expired_tokens
    removed = purge_expired_tokens(engine=engine)   # old "remember me" tokens
    if removed:
        logging.getLogger(__name__).info("Removed %d expired login token(s).", removed)
    return summary
