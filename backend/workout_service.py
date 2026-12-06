"""Workout use-cases: save, delete, recent history, personal bests, target checks.

All datetimes are timezone-aware UTC. Functions open their own transaction
(get_session) unless noted, and raise WorkoutError subclasses (codes, no UI text).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Engine, select
from sqlalchemy.orm import joinedload

from backend import repositories as repo
from backend.db import get_session
from backend.errors import ServiceError
from backend.models import LEVELS, Exercise, WorkoutSession

MIN_DURATION_S = 3
MAX_DURATION_S = 2 * 60 * 60   # 2 hours
MAX_NOTES_LENGTH = 500
MAX_RECENT = 100


# ---- errors -----------------------------------------------------------------
class WorkoutError(ServiceError):
    code = "workout_error"


class NaiveDatetimeError(WorkoutError):
    code = "naive_datetime"            # started_at / ended_at must carry a timezone


class EndBeforeStartError(WorkoutError):
    code, field = "end_not_after_start", "ended_at"


class DurationOutOfRangeError(WorkoutError):
    """Attributes: duration_s, min_s, max_s."""
    code, field = "duration_out_of_range", "duration"


class InvalidLevelError(WorkoutError):
    code, field = "invalid_level", "level"


class InvalidRepCountError(WorkoutError):
    code, field = "invalid_rep_count", "rep_count"


class InvalidValueError(WorkoutError):
    code, field = "invalid_value", "value"


class InvalidFormScoreError(WorkoutError):
    code, field = "invalid_form_score", "form_score"


class NotesTooLongError(WorkoutError):
    code, field = "notes_too_long", "notes"


class UnknownExerciseError(WorkoutError):
    code, field = "unknown_exercise", "exercise"


class UserNotFoundError(WorkoutError):
    code = "user_not_found"


class WorkoutNotFoundError(WorkoutError):
    """Also raised when the workout belongs to someone else (doesn't reveal it exists)."""
    code = "workout_not_found"


# ---- results ----------------------------------------------------------------
@dataclass(frozen=True)
class PersonalBest:
    exercise_slug: str
    exercise_name: str
    kind: str              # "reps" or "hold"
    value: int             # most reps, or longest hold in seconds
    unit: str              # "reps" or "seconds"
    achieved_at: datetime  # UTC; convert to the user's timezone for display
    session_id: int


# ---- helpers ----------------------------------------------------------------
def _check_level(level: str) -> None:
    if level not in LEVELS:
        raise InvalidLevelError()


def _active_user(session, user_id: int):
    user = repo.get_user_by_id(session, user_id)
    if user is None or not user.is_active:
        raise UserNotFoundError()
    return user


# ---- use-cases --------------------------------------------------------------
def save_workout(user_id: int, exercise_slug: str, level: str,
                 started_at: datetime, ended_at: datetime,
                 rep_count: int | None = None, notes: str | None = None,
                 form_score: float | None = None,
                 *, engine: Engine | None = None) -> WorkoutSession:
    """Validate and store a finished workout; duration_s is computed here.

    rep_count is only kept for "reps" exercises (ignored for "hold").
    form_score (0–100) comes from the Virtual Coach; None for manual workouts.
    """
    if started_at is None or ended_at is None or started_at.tzinfo is None or ended_at.tzinfo is None:
        raise NaiveDatetimeError()
    if ended_at <= started_at:
        raise EndBeforeStartError()
    duration = (ended_at - started_at).total_seconds()
    if not MIN_DURATION_S <= duration <= MAX_DURATION_S:
        raise DurationOutOfRangeError(duration_s=int(duration), min_s=MIN_DURATION_S, max_s=MAX_DURATION_S)
    _check_level(level)
    if form_score is not None:
        if isinstance(form_score, bool) or not isinstance(form_score, (int, float))                 or not 0 <= form_score <= 100:
            raise InvalidFormScoreError()
        form_score = round(float(form_score), 1)
    notes = (notes or "").strip() or None
    if notes and len(notes) > MAX_NOTES_LENGTH:
        raise NotesTooLongError(max_length=MAX_NOTES_LENGTH)

    with get_session(engine) as session:
        exercise = repo.get_exercise_by_slug(session, exercise_slug)
        if exercise is None:
            raise UnknownExerciseError()
        if exercise.kind == "reps":
            # bool is a subclass of int; True/False are not rep counts.
            if rep_count is not None and (isinstance(rep_count, bool) or not isinstance(rep_count, int)
                                          or rep_count < 0):
                raise InvalidRepCountError()
        else:
            rep_count = None
        _active_user(session, user_id)
        workout = repo.add_workout_session(session, user_id, exercise_slug, level, started_at, ended_at,
                                           rep_count=rep_count, form_score=form_score, notes=notes)
        workout.exercise  # load while the session is open, so callers can read .exercise
        return workout


def delete_workout(user_id: int, session_id: int, *, engine: Engine | None = None) -> None:
    """Delete one of the user's own workouts."""
    with get_session(engine) as session:
        workout = session.get(WorkoutSession, session_id)
        if workout is None or workout.user_id != user_id:
            raise WorkoutNotFoundError()
        session.delete(workout)


def recent_workouts(user_id: int, limit: int = 10, exercise_slug: str | None = None,
                    *, engine: Engine | None = None) -> list[WorkoutSession]:
    """The user's latest workouts (optionally for one exercise), newest first,
    with .exercise loaded."""
    limit = max(1, min(int(limit), MAX_RECENT))
    with get_session(engine) as session:
        stmt = (select(WorkoutSession)
                .options(joinedload(WorkoutSession.exercise))
                .where(WorkoutSession.user_id == user_id))
        if exercise_slug is not None:
            stmt = stmt.join(Exercise, WorkoutSession.exercise_id == Exercise.id).where(Exercise.slug == exercise_slug)
        stmt = stmt.order_by(WorkoutSession.started_at.desc(), WorkoutSession.id.desc()).limit(limit)
        return list(session.scalars(stmt).unique())


def personal_bests(user_id: int, *, engine: Engine | None = None) -> list[PersonalBest]:
    """Per exercise: longest hold (seconds) or most reps, and when it happened.

    Exercises with no qualifying workout are left out (e.g. reps exercises
    where no rep count was ever recorded). Ties go to the earliest workout.
    Ordered like the exercise catalog.
    """
    with get_session(engine) as session:
        exercises = repo.list_exercises(session)
        workouts = session.scalars(
            select(WorkoutSession).where(WorkoutSession.user_id == user_id)
            .order_by(WorkoutSession.started_at, WorkoutSession.id)
        ).all()

    best: dict[int, WorkoutSession] = {}
    kind_of = {e.id: e.kind for e in exercises}
    for w in workouts:
        value = w.duration_s if kind_of[w.exercise_id] == "hold" else w.rep_count
        if value is None:
            continue
        current = best.get(w.exercise_id)
        current_value = None if current is None else (
            current.duration_s if kind_of[w.exercise_id] == "hold" else current.rep_count)
        if current is None or value > current_value:  # strict: earliest wins ties
            best[w.exercise_id] = w

    results = []
    for ex in exercises:
        w = best.get(ex.id)
        if w is None:
            continue
        hold = ex.kind == "hold"
        results.append(PersonalBest(
            exercise_slug=ex.slug, exercise_name=ex.name, kind=ex.kind,
            value=w.duration_s if hold else w.rep_count, unit="seconds" if hold else "reps",
            achieved_at=w.started_at, session_id=w.id,
        ))
    return results


def target_status(exercise_slug: str, level: str, value: int | float,
                  *, engine: Engine | None = None) -> str:
    """'below', 'within' or 'above' the level target (reps, or seconds for holds)."""
    _check_level(level)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise InvalidValueError()
    with get_session(engine) as session:
        if repo.get_exercise_by_slug(session, exercise_slug) is None:
            raise UnknownExerciseError()
        target = repo.get_level_target(session, exercise_slug, level)
    if value < target.target_min:
        return "below"
    if value > target.target_max:
        return "above"
    return "within"
