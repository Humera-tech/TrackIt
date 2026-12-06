"""ORM models (SQLAlchemy 2.0 declarative style).

Fixed value lists are enforced with CHECK constraints, so the stored values are
plain strings ("free", "Beginner", ...) that are easy to read and query.
All datetimes are stored in UTC (see UTCDateTime).
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Float,
    String, Text, Time, TypeDecorator, UniqueConstraint, text, true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, validates

from backend import catalog
from backend.pose.posture import ISSUES as POSTURE_ISSUES
from backend.security import DEFAULT_TIMEZONE, is_valid_timezone

# ---- allowed values ---------------------------------------------------------
ACCESS_LEVELS = ("free", "premium")
EXERCISE_KINDS = ("reps", "hold")
LEVELS = tuple(catalog.LEVELS)
TARGET_UNITS = ("reps", "seconds")
MEETING_STATUSES = ("booked", "cancelled", "done")
RESOURCE_KINDS = ("blog", "video", "meal")
CHAT_ROLES = ("user", "assistant")


def _in(column: str, values: tuple[str, ...], name: str) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=name)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Timezone-aware datetimes, stored as naive UTC, returned as aware UTC.

    Naive datetimes are rejected so local time can never be saved by mistake:
    use datetime.now(timezone.utc) or attach a tzinfo first.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError(f"Naive datetime {value!r}: pass a timezone-aware datetime (UTC).")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    pass


# ---- users ------------------------------------------------------------------
class User(Base):
    __tablename__ = "users"
    __table_args__ = (_in("access_level", ACCESS_LEVELS, "ck_users_access_level"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)   # stored lowercase
    email: Mapped[str] = mapped_column(String(255), unique=True)     # stored lowercase
    password_hash: Mapped[str] = mapped_column(String(255))
    access_level: Mapped[str] = mapped_column(String(10), default="free", server_default="free")
    timezone: Mapped[str] = mapped_column(String(64), default=DEFAULT_TIMEZONE,
                                          server_default=DEFAULT_TIMEZONE)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    @validates("username", "email")
    def _lowercase(self, key: str, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value

    @validates("timezone")
    def _check_timezone(self, key: str, value: str) -> str:
        if not is_valid_timezone(value):
            raise ValueError(f"Unknown timezone {value!r}.")
        return value

    workout_sessions: Mapped[list[WorkoutSession]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True)
    meetings: Mapped[list[Meeting]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True)
    chat_messages: Mapped[list[ChatMessage]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True)
    posture_sessions: Mapped[list[PostureSession]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True)
    auth_tokens: Mapped[list[AuthToken]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True)

    def __repr__(self) -> str:
        return f"<User {self.id} {self.username!r} {self.access_level}>"



class AuthToken(Base):
    """A "remember me" login token. Only the SHA-256 of the token is stored; the raw
    token lives in the user's browser cookie. Revoked tokens are deleted."""
    __tablename__ = "auth_tokens"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="ck_auth_tokens_expiry"),
        Index("ix_auth_tokens_expires", "expires_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)   # sha256 hex
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    user_agent: Mapped[str | None] = mapped_column(String(255))

    user: Mapped[User] = relationship(back_populates="auth_tokens")

    def __repr__(self) -> str:
        return f"<AuthToken {self.id} user={self.user_id} expires={self.expires_at:%Y-%m-%d}>"

# ---- exercises --------------------------------------------------------------
class Exercise(Base):
    __tablename__ = "exercises"
    __table_args__ = (_in("kind", EXERCISE_KINDS, "ck_exercises_kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(10))
    tutorial_url: Mapped[str | None] = mapped_column(String(500))
    tips: Mapped[list[str]] = mapped_column(JSON, default=list)

    level_targets: Mapped[list[LevelTarget]] = relationship(
        back_populates="exercise", cascade="all, delete-orphan", passive_deletes=True)
    workout_sessions: Mapped[list[WorkoutSession]] = relationship(back_populates="exercise")

    def __repr__(self) -> str:
        return f"<Exercise {self.slug!r}>"


class LevelTarget(Base):
    __tablename__ = "level_targets"
    __table_args__ = (
        UniqueConstraint("exercise_id", "level", name="uq_level_targets_exercise_level"),
        _in("level", LEVELS, "ck_level_targets_level"),
        _in("unit", TARGET_UNITS, "ck_level_targets_unit"),
        CheckConstraint("target_min >= 0 AND target_min <= target_max", name="ck_level_targets_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    exercise_id: Mapped[int] = mapped_column(ForeignKey("exercises.id", ondelete="CASCADE"))
    level: Mapped[str] = mapped_column(String(20))
    target_min: Mapped[int] = mapped_column(Integer)
    target_max: Mapped[int] = mapped_column(Integer)
    unit: Mapped[str] = mapped_column(String(10))

    exercise: Mapped[Exercise] = relationship(back_populates="level_targets")

    def __repr__(self) -> str:
        return f"<LevelTarget {self.exercise_id} {self.level} {self.target_min}-{self.target_max} {self.unit}>"


# ---- workouts ---------------------------------------------------------------
class WorkoutSession(Base):
    __tablename__ = "workout_sessions"
    __table_args__ = (
        Index("ix_workout_sessions_user_started", "user_id", "started_at"),
        _in("level", LEVELS, "ck_workout_sessions_level"),
        CheckConstraint("ended_at >= started_at", name="ck_workout_sessions_order"),
        CheckConstraint("duration_s >= 0", name="ck_workout_sessions_duration"),
        CheckConstraint("rep_count IS NULL OR rep_count >= 0", name="ck_workout_sessions_reps"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # RESTRICT: an exercise with recorded history cannot be deleted.
    exercise_id: Mapped[int] = mapped_column(ForeignKey("exercises.id", ondelete="RESTRICT"), index=True)
    level: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime)
    ended_at: Mapped[datetime] = mapped_column(UTCDateTime)
    duration_s: Mapped[int] = mapped_column(Integer)
    rep_count: Mapped[int | None] = mapped_column(Integer)
    form_score: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User] = relationship(back_populates="workout_sessions")
    exercise: Mapped[Exercise] = relationship(back_populates="workout_sessions")

    def __repr__(self) -> str:
        return f"<WorkoutSession {self.id} user={self.user_id} ex={self.exercise_id} {self.duration_s}s>"


# ---- meetings ---------------------------------------------------------------
class Meeting(Base):
    """A coaching slot. meeting_date / start_time are in the COACH's timezone
    (config.COACH_TIMEZONE), not UTC; meeting_service converts them for display."""
    __tablename__ = "meetings"
    __table_args__ = (
        Index("ix_meetings_user_date", "user_id", "meeting_date"),
        # Only one *booked* meeting per slot. Cancelled/done rows don't block it.
        Index("uq_meetings_booked_slot", "meeting_date", "start_time", unique=True,
              sqlite_where=text("status = 'booked'"), postgresql_where=text("status = 'booked'")),
        _in("status", MEETING_STATUSES, "ck_meetings_status"),
        CheckConstraint("duration_min > 0", name="ck_meetings_duration"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    meeting_date: Mapped[date] = mapped_column(Date)
    start_time: Mapped[time] = mapped_column(Time)
    duration_min: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    status: Mapped[str] = mapped_column(String(10), default="booked", server_default="booked")
    topic: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="meetings")

    def __repr__(self) -> str:
        return f"<Meeting {self.id} {self.meeting_date} {self.start_time} {self.status}>"


# ---- content ----------------------------------------------------------------
class Resource(Base):
    __tablename__ = "resources"
    __table_args__ = (_in("kind", RESOURCE_KINDS, "ck_resources_kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(200), unique=True)  # seed upserts by title
    url: Mapped[str] = mapped_column(String(500))
    author: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    thumbnail_url: Mapped[str | None] = mapped_column(String(500))
    views_label: Mapped[str | None] = mapped_column(String(50))

    def __repr__(self) -> str:
        return f"<Resource {self.kind} {self.title!r}>"


class Faq(Base):
    __tablename__ = "faqs"

    id: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str] = mapped_column(String(300), unique=True)  # seed upserts by question
    answer: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    def __repr__(self) -> str:
        return f"<Faq {self.sort_order} {self.question!r}>"


# ---- chat -------------------------------------------------------------------
class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("ix_chat_messages_user_created", "user_id", "created_at"),
        _in("role", CHAT_ROLES, "ck_chat_messages_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="chat_messages")

    def __repr__(self) -> str:
        return f"<ChatMessage {self.id} {self.role}>"


class ChatUsage(Base):
    """Answered coach-chat messages per user per local day (for the daily limit).
    Kept separately from chat_messages so clearing the chat doesn't reset the limit."""
    __tablename__ = "chat_usage"
    __table_args__ = (
        UniqueConstraint("user_id", "day", name="uq_chat_usage_user_day"),
        CheckConstraint("count >= 0", name="ck_chat_usage_count"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)          # the user's local date
    count: Mapped[int] = mapped_column(Integer, default=0)


# ---- posture ----------------------------------------------------------------
class PostureSession(Base):
    """One Posture Fixer session. good_seconds / score follow backend/pose/posture.py."""
    __tablename__ = "posture_sessions"
    __table_args__ = (
        Index("ix_posture_sessions_user_started", "user_id", "started_at"),
        CheckConstraint("ended_at >= started_at", name="ck_posture_sessions_order"),
        CheckConstraint("duration_s >= 0", name="ck_posture_sessions_duration"),
        CheckConstraint("good_seconds >= 0 AND good_seconds <= duration_s", name="ck_posture_sessions_good"),
        CheckConstraint("score >= 0 AND score <= 100", name="ck_posture_sessions_score"),
        CheckConstraint("alerts_count >= 0", name="ck_posture_sessions_alerts"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime)
    ended_at: Mapped[datetime] = mapped_column(UTCDateTime)
    duration_s: Mapped[int] = mapped_column(Integer)
    good_seconds: Mapped[int] = mapped_column(Integer)
    score: Mapped[float] = mapped_column(Float)
    alerts_count: Mapped[int] = mapped_column(Integer, default=0)

    user: Mapped[User] = relationship(back_populates="posture_sessions")
    events: Mapped[list[PostureEvent]] = relationship(
        back_populates="posture_session", cascade="all, delete-orphan", passive_deletes=True,
        order_by="PostureEvent.ts")

    def __repr__(self) -> str:
        return f"<PostureSession {self.id} user={self.user_id} score={self.score}>"


class PostureEvent(Base):
    """A bad-posture episode that lasted long enough to raise an alert."""
    __tablename__ = "posture_events"
    __table_args__ = (
        _in("issue", POSTURE_ISSUES, "ck_posture_events_issue"),
        CheckConstraint("severity BETWEEN 1 AND 3", name="ck_posture_events_severity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    posture_session_id: Mapped[int] = mapped_column(
        ForeignKey("posture_sessions.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime)
    issue: Mapped[str] = mapped_column(String(30))
    severity: Mapped[int] = mapped_column(Integer)

    posture_session: Mapped[PostureSession] = relationship(back_populates="events")

    def __repr__(self) -> str:
        return f"<PostureEvent {self.issue} sev={self.severity}>"
