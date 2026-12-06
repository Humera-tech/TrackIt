"""Data-access functions. Each takes a Session and returns model objects.

Functions only flush (so new rows get ids). Committing is the caller's job,
normally through `with get_session() as session:`.
Bad input (unknown slug, invalid status, ...) raises ValueError.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import (
    ACCESS_LEVELS, CHAT_ROLES, LEVELS, MEETING_STATUSES, RESOURCE_KINDS,
    ChatMessage, Exercise, Faq, LevelTarget, Meeting, Resource, User, WorkoutSession,
)
from backend.security import DEFAULT_TIMEZONE


def _check(value: str, allowed: tuple[str, ...], field: str) -> None:
    if value not in allowed:
        raise ValueError(f"Invalid {field} {value!r}; expected one of {allowed}.")


def _as_utc_bound(value: date | datetime, *, end: bool) -> datetime:
    """A date becomes midnight UTC (start) or midnight of the next day (end, exclusive)."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("Pass timezone-aware datetimes (or plain dates).")
        return value
    day = value + timedelta(days=1) if end else value
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


# ---- users ------------------------------------------------------------------
def create_user(session: Session, username: str, password_hash: str, email: str,
                access_level: str = "free", timezone: str = DEFAULT_TIMEZONE) -> User:
    """Create a user. Username/email are stored lowercase.

    This is the low-level insert: input rules (username format, password strength)
    and hashing live in backend/auth_service.py.
    """
    username = (username or "").strip()
    email = (email or "").strip()
    if not username:
        raise ValueError("Username must not be empty.")
    if not email:
        raise ValueError("Email is required.")
    _check(access_level, ACCESS_LEVELS, "access_level")
    user = User(username=username, password_hash=password_hash, email=email,
                access_level=access_level, timezone=timezone)
    session.add(user)
    session.flush()  # raises IntegrityError on a duplicate username/email
    return user


def get_user_by_username(session: Session, username: str) -> User | None:
    return session.scalar(select(User).where(User.username == (username or "").strip().lower()))


def get_user_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == (email or "").strip().lower()))


def get_user_by_login(session: Session, username_or_email: str) -> User | None:
    """Look up by email if the value contains '@', otherwise by username."""
    value = (username_or_email or "").strip()
    return get_user_by_email(session, value) if "@" in value else get_user_by_username(session, value)


def get_user_by_id(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)


def delete_user(session: Session, user: User) -> None:
    """Delete a user; their workouts, meetings and chat messages cascade."""
    session.delete(user)
    session.flush()


# ---- exercises --------------------------------------------------------------
def list_exercises(session: Session) -> list[Exercise]:
    return list(session.scalars(select(Exercise).order_by(Exercise.id)))


def get_exercise_by_slug(session: Session, slug: str) -> Exercise | None:
    return session.scalar(select(Exercise).where(Exercise.slug == slug))


def get_level_target(session: Session, slug: str, level: str) -> LevelTarget | None:
    return session.scalar(
        select(LevelTarget)
        .join(Exercise)
        .where(Exercise.slug == slug, LevelTarget.level == level)
    )


# ---- workouts ---------------------------------------------------------------
def add_workout_session(session: Session, user_id: int, exercise_slug: str, level: str,
                        started_at: datetime, ended_at: datetime, *,
                        rep_count: int | None = None, form_score: float | None = None,
                        notes: str | None = None) -> WorkoutSession:
    """Record a finished workout. duration_s is computed from the two timestamps."""
    _check(level, LEVELS, "level")
    exercise = get_exercise_by_slug(session, exercise_slug)
    if exercise is None:
        raise ValueError(f"Unknown exercise {exercise_slug!r}.")
    if ended_at < started_at:
        raise ValueError("ended_at must not be before started_at.")
    workout = WorkoutSession(
        user_id=user_id, exercise_id=exercise.id, level=level,
        started_at=started_at, ended_at=ended_at,
        duration_s=int((ended_at - started_at).total_seconds()),
        rep_count=rep_count, form_score=form_score, notes=notes,
    )
    session.add(workout)
    session.flush()
    return workout


def list_sessions(session: Session, user_id: int,
                  start: date | datetime | None = None, end: date | datetime | None = None,
                  exercise_slug: str | None = None) -> list[WorkoutSession]:
    """A user's workouts, oldest first, filtered by started_at.

    `start`/`end` may be dates (whole days, end inclusive, in UTC) or aware datetimes
    (start inclusive, end exclusive).
    """
    stmt = select(WorkoutSession).where(WorkoutSession.user_id == user_id)
    if start is not None:
        stmt = stmt.where(WorkoutSession.started_at >= _as_utc_bound(start, end=False))
    if end is not None:
        stmt = stmt.where(WorkoutSession.started_at < _as_utc_bound(end, end=True))
    if exercise_slug is not None:
        stmt = stmt.join(Exercise).where(Exercise.slug == exercise_slug)
    return list(session.scalars(stmt.order_by(WorkoutSession.started_at, WorkoutSession.id)))


# ---- meetings ---------------------------------------------------------------
def add_meeting(session: Session, user_id: int, meeting_date: date, start_time: time, *,
                duration_min: int = 30, topic: str | None = None) -> Meeting:
    """Book a meeting. Business rules (no past dates, free slots) come in Phase 3."""
    meeting = Meeting(user_id=user_id, meeting_date=meeting_date, start_time=start_time,
                      duration_min=duration_min, topic=topic, status="booked")
    session.add(meeting)
    session.flush()
    return meeting


def list_meetings(session: Session, user_id: int, upcoming_only: bool = False,
                  today: date | None = None) -> list[Meeting]:
    """A user's meetings by date and time. upcoming_only: booked and from `today` (UTC) on."""
    stmt = select(Meeting).where(Meeting.user_id == user_id)
    if upcoming_only:
        today = today or datetime.now(timezone.utc).date()
        stmt = stmt.where(Meeting.meeting_date >= today, Meeting.status == "booked")
    return list(session.scalars(stmt.order_by(Meeting.meeting_date, Meeting.start_time)))


def update_meeting_status(session: Session, meeting_id: int, status: str) -> Meeting | None:
    """Set a meeting's status. Returns None if the meeting doesn't exist."""
    _check(status, MEETING_STATUSES, "status")
    meeting = session.get(Meeting, meeting_id)
    if meeting is not None:
        meeting.status = status
        session.flush()
    return meeting


# ---- content ----------------------------------------------------------------
def list_resources(session: Session, kind: str | None = None) -> list[Resource]:
    stmt = select(Resource)
    if kind is not None:
        _check(kind, RESOURCE_KINDS, "kind")
        stmt = stmt.where(Resource.kind == kind)
    return list(session.scalars(stmt.order_by(Resource.kind, Resource.id)))


def list_faqs(session: Session) -> list[Faq]:
    return list(session.scalars(select(Faq).order_by(Faq.sort_order, Faq.id)))


# ---- chat -------------------------------------------------------------------
def add_chat_message(session: Session, user_id: int, role: str, content: str) -> ChatMessage:
    _check(role, CHAT_ROLES, "role")
    message = ChatMessage(user_id=user_id, role=role, content=content)
    session.add(message)
    session.flush()
    return message


def list_chat_messages(session: Session, user_id: int, limit: int = 50) -> list[ChatMessage]:
    """The `limit` most recent messages, returned oldest first (ready to display)."""
    stmt = (select(ChatMessage).where(ChatMessage.user_id == user_id)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(limit))
    return list(reversed(list(session.scalars(stmt))))
