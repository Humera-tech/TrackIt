"""Schema-level guarantees: seeding, constraints, foreign keys, cascades, UTC."""
import ast
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError

from backend import catalog
from backend.db import init_db, get_engine, get_session
from backend.models import (
    ChatMessage, Exercise, Faq, LevelTarget, Meeting, Resource, User, WorkoutSession,
)
from backend.repositories import (
    add_chat_message, add_meeting, add_workout_session, create_user,
)
from backend.seed import seed_all
from tests.conftest import utc

SEEDED_TABLES = {Exercise: 5, LevelTarget: 15, Resource: 13, Faq: 7}


def _count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


# ---- seeding ----------------------------------------------------------------
def test_seed_twice_creates_no_duplicates(session):
    first = seed_all(session)
    session.commit()
    second = seed_all(session)
    session.commit()

    assert first == {"exercises": 5, "level_targets": 15, "resources": 13, "faqs": 7}
    assert second == {"exercises": 0, "level_targets": 0, "resources": 0, "faqs": 0}
    for model, expected in SEEDED_TABLES.items():
        assert _count(session, model) == expected, model.__tablename__


def test_seed_updates_changed_catalog_rows_in_place(session, monkeypatch):
    seed_all(session)
    session.commit()
    monkeypatch.setitem(catalog.EXERCISES["push_ups"], "name", "Push-Up (renamed)")
    seed_all(session)
    session.commit()
    names = session.scalars(select(Exercise.name).where(Exercise.slug == "push_ups")).all()
    assert names == ["Push-Up (renamed)"]


def test_init_db_on_a_file_database_is_idempotent(tmp_path, monkeypatch):
    db_file = tmp_path / "nested" / "trackit.db"
    monkeypatch.setenv("TRACKIT_DB_URL", f"sqlite:///{db_file.as_posix()}")
    engine = get_engine()
    try:
        init_db(engine)
        assert init_db(engine) == {"exercises": 0, "level_targets": 0, "resources": 0, "faqs": 0}
        assert db_file.exists()  # parent folder was created automatically
        with get_session(engine) as s:
            for model, expected in SEEDED_TABLES.items():
                assert _count(s, model) == expected
    finally:
        engine.dispose()


def test_seed_creates_no_users(seeded):
    assert _count(seeded, User) == 0


# ---- constraints ------------------------------------------------------------
def test_username_must_be_unique(seeded):
    create_user(seeded, "bob", "h1")
    seeded.commit()
    with pytest.raises(IntegrityError):
        create_user(seeded, "bob", "h2")


def test_email_must_be_unique_but_may_be_null(seeded):
    create_user(seeded, "a", "h", email="same@example.com")
    create_user(seeded, "b", "h")            # NULL email
    create_user(seeded, "c", "h")            # second NULL is fine
    seeded.commit()
    with pytest.raises(IntegrityError):
        create_user(seeded, "d", "h", email="same@example.com")


def test_foreign_keys_are_enforced(seeded):
    assert seeded.execute(text("PRAGMA foreign_keys")).scalar() == 1
    seeded.add(Meeting(user_id=9999, meeting_date=date(2027, 1, 1), start_time=time(10)))
    with pytest.raises(IntegrityError):
        seeded.flush()


def test_check_constraints_reject_bad_values(seeded):
    seeded.add(User(username="x", password_hash="h", access_level="gold"))
    with pytest.raises(IntegrityError):
        seeded.flush()
    seeded.rollback()

    ex = seeded.scalar(select(Exercise).limit(1))
    seeded.add(LevelTarget(exercise_id=ex.id, level="Expert", target_min=1, target_max=2, unit="reps"))
    with pytest.raises(IntegrityError):
        seeded.flush()


def test_level_target_unique_per_exercise_and_level(seeded):
    ex = seeded.scalar(select(Exercise).where(Exercise.slug == "push_ups"))
    seeded.add(LevelTarget(exercise_id=ex.id, level="Beginner", target_min=1, target_max=2, unit="reps"))
    with pytest.raises(IntegrityError):
        seeded.flush()


def test_exercise_with_history_cannot_be_deleted(seeded, user):
    add_workout_session(seeded, user.id, "push_ups", "Beginner", utc(2026, 1, 1, 9), utc(2026, 1, 1, 9, 1))
    seeded.commit()
    with pytest.raises(IntegrityError):
        seeded.execute(delete(Exercise).where(Exercise.slug == "push_ups"))


# ---- cascades ---------------------------------------------------------------
def _give_user_history(session, user):
    add_workout_session(session, user.id, "push_ups", "Beginner", utc(2026, 1, 1, 9), utc(2026, 1, 1, 9, 2))
    add_meeting(session, user.id, date(2027, 1, 1), time(10))
    add_chat_message(session, user.id, "user", "hi")
    session.commit()


def _children(session):
    return [_count(session, m) for m in (WorkoutSession, Meeting, ChatMessage)]


def test_deleting_user_cascades_via_orm(seeded, user):
    _give_user_history(seeded, user)
    assert _children(seeded) == [1, 1, 1]
    seeded.delete(user)
    seeded.commit()
    assert _children(seeded) == [0, 0, 0]
    assert _count(seeded, Exercise) == 5  # reference data untouched


def test_deleting_user_cascades_in_the_database(seeded, user):
    """ON DELETE CASCADE also works for a bulk SQL delete that bypasses the ORM."""
    _give_user_history(seeded, user)
    seeded.execute(delete(User).where(User.id == user.id))
    seeded.commit()
    assert _children(seeded) == [0, 0, 0]


# ---- UTC handling -----------------------------------------------------------
def test_datetimes_are_stored_as_utc(seeded, user):
    ist = timezone(timedelta(hours=5, minutes=30))
    start = datetime(2026, 3, 1, 10, 0, tzinfo=ist)  # 04:30 UTC
    w = add_workout_session(seeded, user.id, "full_plank", "Beginner", start, start + timedelta(seconds=45))
    seeded.commit()

    raw = seeded.execute(text("SELECT started_at FROM workout_sessions WHERE id = :i"), {"i": w.id}).scalar()
    assert str(raw).startswith("2026-03-01 04:30:00")

    seeded.expire_all()
    loaded = seeded.get(WorkoutSession, w.id)
    assert loaded.started_at == start and loaded.started_at.tzinfo == timezone.utc
    assert loaded.duration_s == 45


def test_naive_datetimes_are_rejected(seeded, user):
    with pytest.raises(Exception, match="Naive datetime"):
        add_workout_session(seeded, user.id, "push_ups", "Beginner",
                            datetime(2026, 1, 1, 9), datetime(2026, 1, 1, 9, 1))


def test_created_at_defaults_to_utc(user):
    assert user.created_at.tzinfo == timezone.utc


# ---- architecture rule ------------------------------------------------------
def test_backend_does_not_import_streamlit_or_frontend():
    backend_dir = Path(__file__).resolve().parent.parent / "backend"
    offenders = []
    for path in backend_dir.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            offenders += [f"{path.name}: {n}" for n in names
                          if n.split(".")[0] in ("streamlit", "frontend")]
    assert offenders == []
