"""Virtual meetings with one coach in fixed 30-minute slots.

Storage: Meeting.meeting_date / start_time are in the COACH's timezone
(config.COACH_TIMEZONE). Every comparison with "now" is done on real UTC
instants (see meeting_start_utc), and slots are converted to the user's
timezone for display.

Settings live in config.py (coach hours, slot length, limits). Functions open
their own transaction and raise MeetingError subclasses (codes, no UI text).
`now` parameters exist so callers can pin the clock; leave them out normally.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError

from backend import repositories as repo
from backend.db import get_session
from backend.errors import ServiceError
from backend.models import Meeting
from backend.security import is_valid_timezone
from config import (
    BOOK_DAYS_AHEAD, COACH_TIMEZONE, MAX_UPCOMING_PER_USER, MEETING_END, MEETING_START, SLOT_MINUTES,
)

COACH_TZ = ZoneInfo(COACH_TIMEZONE)
MAX_TOPIC_LENGTH = 200


# ---- errors -----------------------------------------------------------------
class MeetingError(ServiceError):
    code = "meeting_error"


class InvalidTimezoneError(MeetingError):
    code, field = "invalid_timezone", "timezone"


class SlotInPastError(MeetingError):
    code = "slot_in_past"


class TooFarAheadError(MeetingError):
    """Attribute: days_ahead (the limit)."""
    code = "too_far_ahead"


class OutsideCoachHoursError(MeetingError):
    """Attributes: start, end (coach hours, coach timezone)."""
    code, field = "outside_coach_hours", "start_time"


class NotOnSlotBoundaryError(MeetingError):
    """Attribute: slot_minutes."""
    code, field = "not_on_slot_boundary", "start_time"


class SlotTakenError(MeetingError):
    code = "slot_taken"


class TooManyUpcomingError(MeetingError):
    """Attribute: limit."""
    code = "too_many_upcoming"


class TopicTooLongError(MeetingError):
    code, field = "topic_too_long", "topic"


class UserNotFoundError(MeetingError):
    code = "user_not_found"


class MeetingNotFoundError(MeetingError):
    """Also raised for someone else's meeting (doesn't reveal it exists)."""
    code = "meeting_not_found"


class MeetingNotCancellableError(MeetingError):
    """Attribute: reason = "not_booked" (already cancelled/done) or "already_started"."""
    code = "meeting_not_cancellable"


# ---- results / helpers ------------------------------------------------------
@dataclass(frozen=True)
class Slot:
    coach_date: date        # pass these two to book_meeting()
    coach_time: time
    starts_at: datetime     # UTC
    local_start: datetime   # in the user's timezone (for display)
    local_end: datetime


def _utcnow(now: datetime | None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def coach_slot_times() -> list[time]:
    """Every slot start in coach hours, e.g. 10:00, 10:30 … 17:30."""
    times, current = [], datetime.combine(date.min, MEETING_START)
    last_start = datetime.combine(date.min, MEETING_END) - timedelta(minutes=SLOT_MINUTES)
    while current <= last_start:
        times.append(current.time())
        current += timedelta(minutes=SLOT_MINUTES)
    return times


def meeting_start_utc(meeting_date: date, start_time: time) -> datetime:
    """The real UTC instant of a coach-time date + time."""
    return datetime.combine(meeting_date, start_time, tzinfo=COACH_TZ).astimezone(timezone.utc)


def meeting_local_times(meeting: Meeting, tz: str) -> tuple[datetime, datetime]:
    """(start, end) of a stored meeting in the user's timezone."""
    start = meeting_start_utc(meeting.meeting_date, meeting.start_time).astimezone(ZoneInfo(tz))
    return start, start + timedelta(minutes=meeting.duration_min)


def _check_tz(tz: str) -> ZoneInfo:
    if not is_valid_timezone(tz):
        raise InvalidTimezoneError()
    return ZoneInfo(tz)


def _last_bookable_date(now_utc: datetime) -> date:
    return now_utc.astimezone(COACH_TZ).date() + timedelta(days=BOOK_DAYS_AHEAD)


def _booked_slots(session, first: date, last: date) -> set[tuple[date, time]]:
    rows = session.execute(
        select(Meeting.meeting_date, Meeting.start_time)
        .where(Meeting.status == "booked", Meeting.meeting_date.between(first, last))
    ).all()
    return {(d, t) for d, t in rows}


def _mark_finished_as_done(session, meetings, now_utc: datetime) -> None:
    for m in meetings:
        end = meeting_start_utc(m.meeting_date, m.start_time) + timedelta(minutes=m.duration_min)
        if m.status == "booked" and end <= now_utc:
            m.status = "done"
    session.flush()


# ---- use-cases --------------------------------------------------------------
def available_slots(on_date: date, user_tz: str, *, now: datetime | None = None,
                    engine: Engine | None = None) -> list[Slot]:
    """Free slots whose start falls on `on_date` in the user's timezone.

    Removes slots that have started, are beyond the booking window, or are
    already booked by anyone. Sorted by time.
    """
    tz = _check_tz(user_tz)
    now_utc = _utcnow(now)
    day_start = datetime.combine(on_date, time.min, tzinfo=tz).astimezone(timezone.utc)
    day_end = datetime.combine(on_date + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)

    # The user's local day can overlap two or three coach days.
    first = day_start.astimezone(COACH_TZ).date()
    last = (day_end - timedelta(microseconds=1)).astimezone(COACH_TZ).date()
    last_bookable = _last_bookable_date(now_utc)

    with get_session(engine) as session:
        taken = _booked_slots(session, first, last)

    slots = []
    coach_day = first
    while coach_day <= last:
        for t in coach_slot_times():
            start = meeting_start_utc(coach_day, t)
            if not (day_start <= start < day_end):
                continue
            if start <= now_utc or coach_day > last_bookable or (coach_day, t) in taken:
                continue
            local = start.astimezone(tz)
            slots.append(Slot(coach_day, t, start, local, local + timedelta(minutes=SLOT_MINUTES)))
        coach_day += timedelta(days=1)
    return sorted(slots, key=lambda s: s.starts_at)


def book_meeting(user_id: int, on_date: date, start_time: time, topic: str | None = None,
                 *, now: datetime | None = None, engine: Engine | None = None) -> Meeting:
    """Book the slot on `on_date` at `start_time`, both in COACH time
    (use Slot.coach_date / Slot.coach_time from available_slots())."""
    start_time = start_time.replace(tzinfo=None)
    slot_offset = (datetime.combine(date.min, start_time) - datetime.combine(date.min, MEETING_START))
    slot_end = (datetime.combine(date.min, start_time) + timedelta(minutes=SLOT_MINUTES)).time()
    if start_time < MEETING_START or slot_end > MEETING_END or slot_end <= start_time:
        raise OutsideCoachHoursError(start=MEETING_START, end=MEETING_END)
    if slot_offset.total_seconds() % (SLOT_MINUTES * 60) != 0:
        raise NotOnSlotBoundaryError(slot_minutes=SLOT_MINUTES)

    now_utc = _utcnow(now)
    if meeting_start_utc(on_date, start_time) <= now_utc:
        raise SlotInPastError()
    if on_date > _last_bookable_date(now_utc):
        raise TooFarAheadError(days_ahead=BOOK_DAYS_AHEAD)
    topic = (topic or "").strip() or None
    if topic and len(topic) > MAX_TOPIC_LENGTH:
        raise TopicTooLongError(max_length=MAX_TOPIC_LENGTH)

    with get_session(engine) as session:
        user = repo.get_user_by_id(session, user_id)
        if user is None or not user.is_active:
            raise UserNotFoundError()

        mine = session.scalars(select(Meeting).where(Meeting.user_id == user_id,
                                                     Meeting.status == "booked")).all()
        _mark_finished_as_done(session, mine, now_utc)
        upcoming = [m for m in mine if m.status == "booked"
                    and meeting_start_utc(m.meeting_date, m.start_time) > now_utc]
        if len(upcoming) >= MAX_UPCOMING_PER_USER:
            raise TooManyUpcomingError(limit=MAX_UPCOMING_PER_USER)

        if (on_date, start_time) in _booked_slots(session, on_date, on_date):
            raise SlotTakenError()
        try:
            meeting = repo.add_meeting(session, user_id, on_date, start_time,
                                       duration_min=SLOT_MINUTES, topic=topic)
        except IntegrityError:
            # Someone else booked it between our check and insert (partial unique index).
            raise SlotTakenError() from None
        return meeting


def cancel_meeting(user_id: int, meeting_id: int, *, now: datetime | None = None,
                   engine: Engine | None = None) -> Meeting:
    """Cancel one of the user's own booked meetings, before it starts."""
    now_utc = _utcnow(now)
    with get_session(engine) as session:
        meeting = session.get(Meeting, meeting_id)
        if meeting is None or meeting.user_id != user_id:
            raise MeetingNotFoundError()
        if meeting.status != "booked":
            raise MeetingNotCancellableError(reason="not_booked")
        if meeting_start_utc(meeting.meeting_date, meeting.start_time) <= now_utc:
            raise MeetingNotCancellableError(reason="already_started")
        meeting.status = "cancelled"
        return meeting


def list_meetings(user_id: int, upcoming_only: bool = False, *, now: datetime | None = None,
                  engine: Engine | None = None) -> list[Meeting]:
    """The user's meetings by start time. Booked meetings that have ended are
    saved as "done" first. upcoming_only: booked and not started yet."""
    now_utc = _utcnow(now)
    with get_session(engine) as session:
        meetings = session.scalars(
            select(Meeting).where(Meeting.user_id == user_id)
            .order_by(Meeting.meeting_date, Meeting.start_time, Meeting.id)
        ).all()
        _mark_finished_as_done(session, meetings, now_utc)
    if upcoming_only:
        meetings = [m for m in meetings if m.status == "booked"
                    and meeting_start_utc(m.meeting_date, m.start_time) > now_utc]
    return list(meetings)
