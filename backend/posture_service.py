"""Posture Fixer sessions: start, save (with events), add events, history, weekly summary.

A session is only written to the database when it is saved (start_posture_session
just validates the user and fixes the start time), so an abandoned camera
session never leaves half-finished rows. Raises PostureError subclasses.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Iterable
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select
from sqlalchemy.orm import selectinload

from backend import repositories as repo
from backend.db import get_session
from backend.errors import ServiceError
from backend.models import PostureEvent, PostureSession
from backend.pose.posture import ISSUES
from backend.security import is_valid_timezone

MIN_SESSION_S = 10
MAX_SESSION_S = 12 * 60 * 60
EVENT_TOLERANCE = timedelta(seconds=5)  # events may be stamped slightly outside the session


# ---- errors -----------------------------------------------------------------
class PostureError(ServiceError):
    code = "posture_error"


class PostureUserNotFoundError(PostureError):
    code = "user_not_found"


class PostureNaiveDatetimeError(PostureError):
    code = "naive_datetime"


class PostureDurationError(PostureError):
    """Attributes: duration_s, min_s, max_s."""
    code = "posture_duration_out_of_range"


class InvalidGoodSecondsError(PostureError):
    code = "invalid_good_seconds"


class InvalidPostureScoreError(PostureError):
    code = "invalid_posture_score"


class InvalidPostureEventError(PostureError):
    """Attribute: reason ("issue", "severity" or "time")."""
    code = "invalid_posture_event"


class PostureSessionNotFoundError(PostureError):
    code = "posture_session_not_found"


class PostureTimezoneError(PostureError):
    code = "invalid_timezone"


# ---- inputs / results -------------------------------------------------------
@dataclass(frozen=True)
class PostureDraft:
    """A started-but-not-saved session (nothing is in the database yet)."""
    user_id: int
    started_at: datetime


@dataclass(frozen=True)
class EventInput:
    ts: datetime          # timezone-aware
    issue: str            # one of backend.pose.posture.ISSUES
    severity: int         # 1–3


@dataclass(frozen=True)
class WeeklyPostureSummary:
    start_date: datetime   # local midnight, 6 days before today
    end_date: datetime     # local midnight after today (exclusive)
    sessions: int
    total_seconds: int
    good_seconds: int
    avg_score: float | None          # weighted by session length
    alerts: int
    most_common_issue: str | None    # an ISSUES code


# ---- helpers ----------------------------------------------------------------
def _aware(dt: datetime) -> datetime:
    if dt is None or dt.tzinfo is None:
        raise PostureNaiveDatetimeError()
    return dt


def _active_user(session, user_id: int):
    user = repo.get_user_by_id(session, user_id)
    if user is None or not user.is_active:
        raise PostureUserNotFoundError()
    return user


def _check_events(events: Iterable[EventInput], started_at: datetime, ended_at: datetime) -> list[EventInput]:
    checked = []
    for e in events:
        if e.issue not in ISSUES:
            raise InvalidPostureEventError(reason="issue")
        if isinstance(e.severity, bool) or not isinstance(e.severity, int) or not 1 <= e.severity <= 3:
            raise InvalidPostureEventError(reason="severity")
        ts = _aware(e.ts)
        if not started_at - EVENT_TOLERANCE <= ts <= ended_at + EVENT_TOLERANCE:
            raise InvalidPostureEventError(reason="time")
        checked.append(EventInput(min(max(ts, started_at), ended_at), e.issue, e.severity))
    return checked


# ---- use-cases --------------------------------------------------------------
def start_posture_session(user_id: int, started_at: datetime | None = None,
                          *, engine: Engine | None = None) -> PostureDraft:
    """Check the user and fix the start time. Nothing is saved yet."""
    started_at = _aware(started_at) if started_at is not None else datetime.now(timezone.utc)
    with get_session(engine) as session:
        _active_user(session, user_id)
    return PostureDraft(user_id=user_id, started_at=started_at)


def save_posture_session(draft: PostureDraft, ended_at: datetime, good_seconds: float, alerts_count: int,
                         events: Iterable[EventInput] = (), score: float | None = None,
                         *, engine: Engine | None = None) -> PostureSession:
    """Validate and store a finished session together with its events.

    score defaults to good_seconds / duration (0–100). good_seconds is clamped
    to the session length (the analyser's clock and the wall clock can differ
    by a fraction of a second).
    """
    started_at, ended_at = _aware(draft.started_at), _aware(ended_at)
    duration = (ended_at - started_at).total_seconds()
    if not MIN_SESSION_S <= duration <= MAX_SESSION_S:
        raise PostureDurationError(duration_s=int(duration), min_s=MIN_SESSION_S, max_s=MAX_SESSION_S)
    if good_seconds is None or good_seconds < 0:
        raise InvalidGoodSecondsError()
    duration_s = int(duration)
    good = min(int(round(good_seconds)), duration_s)
    if score is None:
        score = 100.0 * good / duration_s if duration_s else 0.0
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100:
        raise InvalidPostureScoreError()
    checked = _check_events(events, started_at, ended_at)

    with get_session(engine) as session:
        _active_user(session, draft.user_id)
        row = PostureSession(user_id=draft.user_id, started_at=started_at, ended_at=ended_at,
                             duration_s=duration_s, good_seconds=good, score=round(float(score), 1),
                             alerts_count=max(int(alerts_count), len(checked)))
        row.events = [PostureEvent(ts=e.ts, issue=e.issue, severity=e.severity) for e in checked]
        session.add(row)
        session.flush()
        return row


def add_posture_events(user_id: int, posture_session_id: int, events: Iterable[EventInput],
                       *, engine: Engine | None = None) -> int:
    """Append events to one of the user's saved sessions. Returns how many were added."""
    with get_session(engine) as session:
        row = session.get(PostureSession, posture_session_id)
        if row is None or row.user_id != user_id:
            raise PostureSessionNotFoundError()
        checked = _check_events(events, row.started_at, row.ended_at)
        for e in checked:
            row.events.append(PostureEvent(ts=e.ts, issue=e.issue, severity=e.severity))
        row.alerts_count = max(row.alerts_count, len(row.events))
        return len(checked)


def recent_posture_sessions(user_id: int, limit: int = 10, *, engine: Engine | None = None) -> list[PostureSession]:
    """Newest first, with .events loaded."""
    limit = max(1, min(int(limit), 100))
    with get_session(engine) as session:
        stmt = (select(PostureSession).options(selectinload(PostureSession.events))
                .where(PostureSession.user_id == user_id)
                .order_by(PostureSession.started_at.desc(), PostureSession.id.desc()).limit(limit))
        return list(session.scalars(stmt))


def weekly_summary(user_id: int, tz: str, *, today=None, engine: Engine | None = None) -> WeeklyPostureSummary:
    """The last 7 local days (today + 6 before) in the user's timezone."""
    if not is_valid_timezone(tz):
        raise PostureTimezoneError()
    zone = ZoneInfo(tz)
    today = today or datetime.now(zone).date()
    start = datetime.combine(today - timedelta(days=6), time.min, tzinfo=zone)
    end = datetime.combine(today + timedelta(days=1), time.min, tzinfo=zone)

    with get_session(engine) as session:
        rows = list(session.scalars(
            select(PostureSession).options(selectinload(PostureSession.events))
            .where(PostureSession.user_id == user_id,
                   PostureSession.started_at >= start.astimezone(timezone.utc),
                   PostureSession.started_at < end.astimezone(timezone.utc))
        ))

    total = sum(r.duration_s for r in rows)
    issues = Counter(e.issue for r in rows for e in r.events)
    return WeeklyPostureSummary(
        start_date=start, end_date=end, sessions=len(rows), total_seconds=total,
        good_seconds=sum(r.good_seconds for r in rows),
        avg_score=round(sum(r.score * r.duration_s for r in rows) / total, 1) if total else None,
        alerts=sum(r.alerts_count for r in rows),
        most_common_issue=issues.most_common(1)[0][0] if issues else None,
    )
