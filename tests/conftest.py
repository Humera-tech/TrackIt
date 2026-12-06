"""Shared fixtures: every test gets a brand-new in-memory SQLite database."""
from datetime import datetime, timezone

import pytest

from backend.db import SessionLocal, get_engine
from backend.models import Base
from backend.repositories import create_user
from backend.seed import seed_all

IN_MEMORY_URL = "sqlite:///:memory:"


@pytest.fixture
def engine(monkeypatch):
    """Fresh in-memory engine with all tables, selected via TRACKIT_DB_URL."""
    monkeypatch.setenv("TRACKIT_DB_URL", IN_MEMORY_URL)
    eng = get_engine()  # no url -> must pick up the env override
    assert str(eng.url) == IN_MEMORY_URL
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine):
    """A plain session (tests control commit/rollback themselves)."""
    s = SessionLocal(bind=engine)
    yield s
    s.rollback()
    s.close()


@pytest.fixture
def seeded(session):
    """Session with the catalog seed applied."""
    seed_all(session)
    session.commit()
    return session


@pytest.fixture
def user(seeded):
    u = create_user(seeded, "alice", "hash-not-checked-here", email="alice@example.com")
    seeded.commit()
    return u


def utc(*args) -> datetime:
    """Shorthand: utc(2026, 1, 5, 9, 30) -> aware UTC datetime."""
    return datetime(*args, tzinfo=timezone.utc)
