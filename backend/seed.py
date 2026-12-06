"""Seed reference data from backend/catalog.py.

Every function upserts by natural key (exercise slug, (exercise, level),
resource title, FAQ question), so running the seed again updates rows in
place instead of duplicating them. Resources and FAQs that are no longer in
the catalog are deleted.

Users are never seeded, except the optional development demo account
(off by default; see demo_user_enabled()).
"""
from __future__ import annotations

import logging
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import catalog
from backend import repositories as repo
from backend.models import Exercise, Faq, LevelTarget, Resource, WorkoutSession
from backend.security import hash_password
from config import DEMO_USER_ENV_VAR, read_secrets

log = logging.getLogger(__name__)

# Development-only demo account. Never enable on a shared/public deployment.
DEMO_USERNAME = "demo"
DEMO_PASSWORD = "Demo1234"
DEMO_EMAIL = "demo@trackit.local"

_UNIT_FOR_KIND = {"reps": "reps", "hold": "seconds"}
_RESOURCE_FIELDS = ("kind", "url", "author", "description", "thumbnail_url", "views_label")


def _upsert(session: Session, model, key: dict, values: dict) -> bool:
    """Insert or update one row matched by `key`. Returns True if inserted."""
    obj = session.scalar(select(model).filter_by(**key))
    created = obj is None
    if created:
        obj = model(**key)
        session.add(obj)
    for field, value in values.items():
        setattr(obj, field, value)
    session.flush()
    return created


def seed_exercises(session: Session) -> tuple[int, int]:
    """Upsert exercises and their level targets. Returns (exercises, targets) inserted."""
    new_ex = new_targets = 0
    for slug, data in catalog.EXERCISES.items():
        new_ex += _upsert(session, Exercise, {"slug": slug}, {
            "name": data["name"],
            "kind": data["kind"],
            "tutorial_url": data["tutorial_url"],
            "tips": list(data["tips"]),
        })
        exercise = session.scalar(select(Exercise).filter_by(slug=slug))
        for level, (low, high) in data["targets"].items():
            new_targets += _upsert(session, LevelTarget, {"exercise_id": exercise.id, "level": level}, {
                "target_min": low,
                "target_max": high,
                "unit": _UNIT_FOR_KIND[data["kind"]],
            })
    return new_ex, new_targets


def _remove_stale(session: Session, model, column, keep: set[str]) -> int:
    """Delete rows whose natural key is no longer in the catalog (old sample content)."""
    stale = list(session.scalars(select(model).where(column.not_in(keep))))
    for obj in stale:
        session.delete(obj)
    session.flush()
    if stale:
        log.info("Removed %d old %s row(s).", len(stale), model.__tablename__)
    return len(stale)


def seed_resources(session: Session) -> int:
    """Upsert catalog resources and remove any that are no longer listed."""
    inserted = 0
    for item in catalog.RESOURCES:
        values = {f: item.get(f) for f in _RESOURCE_FIELDS}
        inserted += _upsert(session, Resource, {"title": item["title"]}, values)
    _remove_stale(session, Resource, Resource.title, {r["title"] for r in catalog.RESOURCES})
    return inserted


def seed_faqs(session: Session) -> int:
    """Upsert catalog FAQs and remove any that are no longer listed."""
    inserted = 0
    for order, (question, answer) in enumerate(catalog.FAQS, start=1):
        inserted += _upsert(session, Faq, {"question": question}, {"answer": answer, "sort_order": order})
    _remove_stale(session, Faq, Faq.question, {q for q, _ in catalog.FAQS})
    return inserted


def demo_user_enabled() -> bool:
    """TRACKIT_DEMO_USER=1 (env) or `demo_user = true` in the secrets."""
    if os.environ.get(DEMO_USER_ENV_VAR, "").strip().lower() in ("1", "true", "yes"):
        return True
    return read_secrets().get("demo_user") is True


def seed_demo_user(session: Session) -> int:
    """Create the premium demo account if it doesn't exist. Returns 1 if created."""
    if repo.get_user_by_username(session, DEMO_USERNAME) or repo.get_user_by_email(session, DEMO_EMAIL):
        return 0
    repo.create_user(session, DEMO_USERNAME, hash_password(DEMO_PASSWORD), DEMO_EMAIL,
                     access_level="premium")
    log.warning("Created development demo account %r.", DEMO_USERNAME)
    return 1


def seed_demo_workouts(session: Session) -> int:
    """Give the demo user ~60 days of history, but only if they have none yet."""
    from backend.demo_data import generate_demo_workouts  # dev-only module, loaded on demand

    user = repo.get_user_by_username(session, DEMO_USERNAME)
    if user is None:
        return 0
    has_any = session.scalar(select(WorkoutSession.id).where(WorkoutSession.user_id == user.id).limit(1))
    if has_any is not None:
        return 0
    added = generate_demo_workouts(user.id, days=60, session=session)
    log.warning("Added %d demo workouts for %r.", added, DEMO_USERNAME)
    return added


def seed_all(session: Session) -> dict[str, int]:
    """Run every seeder. Returns rows inserted per table (0s on a re-run).

    The "demo_user" / "demo_workouts" keys only appear when the demo flag is on.
    """
    exercises, targets = seed_exercises(session)
    summary = {
        "exercises": exercises,
        "level_targets": targets,
        "resources": seed_resources(session),
        "faqs": seed_faqs(session),
    }
    if demo_user_enabled():
        summary["demo_user"] = seed_demo_user(session)
        summary["demo_workouts"] = seed_demo_workouts(session)
    return summary
