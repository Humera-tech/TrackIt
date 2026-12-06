"""Tiny schema upgrade for the users table (no migration tool yet).

Phase 2 added users.timezone / is_active / last_login_at and made email NOT NULL.
SQLite can't add those in place cleanly, so if an old users table is found it is
dropped together with every table that references it, and init_db() recreates
them. This only happens when ALL of those tables are empty; otherwise it stops
with an error instead of deleting anyone's data.

Works on SQLite and Postgres: it only uses SQLAlchemy's inspector and plain
COUNT queries. (A new Postgres database never has the old table, so nothing runs there.)

TODO: switch to Alembic once real user data exists.
"""
from __future__ import annotations

import logging

from sqlalchemy import Engine, Table, func, inspect, select
from sqlalchemy.exc import IntegrityError, OperationalError

from backend.models import Base, User

log = logging.getLogger(__name__)

REQUIRED_USER_COLUMNS = {"timezone", "is_active", "last_login_at"}


class MigrationError(RuntimeError):
    """The schema is outdated but tables hold data, so nothing was dropped."""


def _dependents_of(table: Table) -> list[Table]:
    """Tables that reference `table` (directly or indirectly) via foreign keys."""
    found: list[Table] = []
    frontier = [table]
    while frontier:
        target = frontier.pop()
        for t in Base.metadata.sorted_tables:
            if t not in found and t is not table and any(fk.column.table is target for fk in t.foreign_keys):
                found.append(t)
                frontier.append(t)
    return found


def users_table_is_outdated(engine: Engine) -> bool:
    inspector = inspect(engine)
    if not inspector.has_table(User.__tablename__):
        return False  # fresh database; create_all will build it
    columns = {c["name"]: c for c in inspector.get_columns(User.__tablename__)}
    missing = REQUIRED_USER_COLUMNS - columns.keys()
    email_nullable = columns.get("email", {}).get("nullable", True)
    return bool(missing) or email_nullable


def migrate(engine: Engine) -> list[str]:
    """Bring the users table up to date. Returns the names of dropped tables."""
    if not users_table_is_outdated(engine):
        return []

    users = User.__table__
    to_drop = [users, *_dependents_of(users)]
    existing = set(inspect(engine).get_table_names())
    to_drop = [t for t in to_drop if t.name in existing]

    with engine.connect() as conn:
        non_empty = {t.name: n for t in to_drop
                     if (n := conn.scalar(select(func.count()).select_from(t))) > 0}
    if non_empty:
        raise MigrationError(
            f"The users table needs new columns, but these tables contain data: {non_empty}. "
            "Nothing was changed. "
            + ("Back up and delete data/trackit.db, or migrate by hand." if engine.dialect.name == "sqlite"
               else "Back up the database and migrate the users table by hand.")
        )

    Base.metadata.drop_all(engine, tables=to_drop)  # dependency order handled by SQLAlchemy
    names = [t.name for t in to_drop]
    log.warning("Recreating outdated (empty) tables: %s", ", ".join(names))
    return names


def ensure_indexes(engine: Engine) -> list[str]:
    """Create indexes defined on the models but missing from existing tables.

    create_all() only adds indexes when it creates a table, so indexes added in
    later phases (e.g. uq_meetings_booked_slot) are created here. If a unique
    index can't be built because existing rows break it, that index is skipped
    with a warning instead of stopping the app.
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    created = []
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        present = {ix["name"] for ix in inspector.get_indexes(table.name)}
        for index in table.indexes:
            if index.name in present:
                continue
            try:
                index.create(engine)
                created.append(index.name)
            except (IntegrityError, OperationalError) as exc:
                log.warning("Could not create index %s: %s", index.name, exc)
    if created:
        log.warning("Created missing indexes: %s", ", ".join(created))
    return created
