"""Dashboard statistics with pandas.

Workouts are stored in UTC. Every function here takes a date range in the
user's LOCAL calendar plus the user's timezone: the range is turned into
UTC instants for the query, then results are grouped by local day/week/month.
Optional `exercises` (list of slugs) limits results to those exercises;
None means all of them.
Raises StatsError subclasses (codes, no UI text).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import Engine, select

from backend import repositories as repo
from backend.db import get_session
from backend.errors import ServiceError
from backend.models import WorkoutSession
from backend.security import is_valid_timezone
from backend.timeutils import format_duration

# Dashboard "Time Frame" option -> pandas period frequency (weeks start Monday).
FRAMES = {"Daily": "D", "Weekly": "W-SUN", "Monthly": "M", "Quarterly": "Q"}
METRICS = ("duration", "reps", "sessions")
MAX_RANGE_DAYS = 731  # "2 years", inclusive of both ends (allows one leap day)

_RAW_COLUMNS = ["id", "exercise_slug", "exercise", "kind", "level", "started_at", "ended_at",
                "duration_s", "rep_count", "form_score", "notes"]


# ---- errors -----------------------------------------------------------------
class StatsError(ServiceError):
    code = "stats_error"


class InvalidDateRangeError(StatsError):
    code, field = "start_after_end", "start_date"


class RangeTooLongError(StatsError):
    """Attribute: max_days."""
    code, field = "range_too_long", "end_date"


class InvalidTimezoneError(StatsError):
    code, field = "invalid_timezone", "timezone"


class InvalidFrameError(StatsError):
    code, field = "invalid_frame", "frame"


class InvalidMetricError(StatsError):
    code, field = "invalid_metric", "metric"


class UnknownExerciseError(StatsError):
    code, field = "unknown_exercise", "exercises"


# ---- results ----------------------------------------------------------------
@dataclass(frozen=True)
class Summary:
    total_sessions: int
    total_active_s: int          # seconds
    total_reps: int
    active_days: int             # distinct local days with a workout
    current_streak: int          # consecutive local days up to today (ignores the filters)
    longest_streak: int          # longest run of consecutive local days in the range
    favourite_exercise: str | None  # most sessions (ties: more total time)
    avg_form_score: float | None = None  # mean of Virtual Coach scores; None if none scored
    scored_sessions: int = 0             # sessions that have a form score


# ---- range handling ---------------------------------------------------------
def _validate(start_date: date, end_date: date, tz: str) -> ZoneInfo:
    if not is_valid_timezone(tz):
        raise InvalidTimezoneError()
    if start_date > end_date:
        raise InvalidDateRangeError()
    if (end_date - start_date).days + 1 > MAX_RANGE_DAYS:
        raise RangeTooLongError(max_days=MAX_RANGE_DAYS)
    return ZoneInfo(tz)


def local_range_to_utc(start_date: date, end_date: date, tz: str) -> tuple[datetime, datetime]:
    """UTC [start, end) covering whole local days start_date..end_date (inclusive)."""
    zone = _validate(start_date, end_date, tz)
    start = datetime.combine(start_date, time.min, tzinfo=zone).astimezone(timezone.utc)
    end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=zone).astimezone(timezone.utc)
    return start, end


def _load(user_id: int, start_date: date, end_date: date, tz: str, engine: Engine | None,
          exercise_slugs: list[str] | None = None) -> tuple[pd.DataFrame, list[tuple[str, str, str]]]:
    """Workouts in the local range as a DataFrame, plus the selected exercises
    (slug, name, kind) in catalog order."""
    start_utc, end_utc = local_range_to_utc(start_date, end_date, tz)
    with get_session(engine) as session:
        catalog = repo.list_exercises(session)
        if exercise_slugs is not None:
            unknown = set(exercise_slugs) - {e.slug for e in catalog}
            if unknown:
                raise UnknownExerciseError(slugs=sorted(unknown))
        exercises = [(e.slug, e.name, e.kind) for e in catalog
                     if exercise_slugs is None or e.slug in exercise_slugs]
        by_id = {e.id: e for e in catalog}
        rows = [{
            "id": w.id, "exercise_slug": by_id[w.exercise_id].slug, "exercise": by_id[w.exercise_id].name,
            "kind": by_id[w.exercise_id].kind, "level": w.level, "started_at": w.started_at,
            "ended_at": w.ended_at, "duration_s": w.duration_s, "rep_count": w.rep_count,
            "form_score": w.form_score, "notes": w.notes,
        } for w in repo.list_sessions(session, user_id, start_utc, end_utc)]

    df = pd.DataFrame(rows, columns=_RAW_COLUMNS)
    if exercise_slugs is not None:
        df = df[df["exercise_slug"].isin(exercise_slugs)].copy()
    df["started_at"] = pd.to_datetime(df["started_at"], utc=True)
    df["ended_at"] = pd.to_datetime(df["ended_at"], utc=True)
    df["duration_s"] = df["duration_s"].astype("int64")
    df["rep_count"] = df["rep_count"].astype("Int64")  # nullable integer
    df["form_score"] = pd.to_numeric(df["form_score"], errors="coerce").astype("Float64")
    df["local_start"] = df["started_at"].dt.tz_convert(tz)
    df["local_end"] = df["ended_at"].dt.tz_convert(tz)
    df["local_date"] = df["local_start"].dt.date
    return df, exercises


def _longest_streak(days: set[date]) -> int:
    longest = run = 0
    previous = None
    for day in sorted(days):
        run = run + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    return longest


def current_streak(user_id: int, tz: str, *, engine: Engine | None = None) -> int:
    """Consecutive local days with a workout, counting back from today over ALL
    workouts (no date or exercise filter). If nothing is done today yet, the
    count starts from yesterday, so the streak isn't "broken" mid-day."""
    if not is_valid_timezone(tz):
        raise InvalidTimezoneError()
    zone = ZoneInfo(tz)
    today = datetime.now(zone).date()
    with get_session(engine) as session:
        starts = session.scalars(select(WorkoutSession.started_at)
                                 .where(WorkoutSession.user_id == user_id)).all()
    days = {s.astimezone(zone).date() for s in starts}
    cursor = today if today in days else today - timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


# ---- public API -------------------------------------------------------------
def summary(user_id: int, start_date: date, end_date: date, tz: str,
            exercises: list[str] | None = None, *, engine: Engine | None = None) -> Summary:
    """Headline numbers for the range (local days in `tz`). current_streak
    ignores the range and exercise filter (see current_streak())."""
    df, _ = _load(user_id, start_date, end_date, tz, engine, exercises)
    current = current_streak(user_id, tz, engine=engine)
    if df.empty:
        return Summary(0, 0, 0, 0, current, 0, None)

    longest = _longest_streak(set(df["local_date"]))
    scored = df["form_score"].dropna()
    favourite = (df.groupby("exercise")
                 .agg(n=("id", "size"), t=("duration_s", "sum"))
                 .sort_values(["n", "t"], ascending=False)
                 .index[0])
    return Summary(
        total_sessions=len(df),
        total_active_s=int(df["duration_s"].sum()),
        total_reps=int(df["rep_count"].fillna(0).sum()),
        active_days=df["local_date"].nunique(),
        current_streak=current,
        longest_streak=longest,
        favourite_exercise=str(favourite),
        avg_form_score=None if scored.empty else round(float(scored.mean()), 1),
        scored_sessions=int(scored.size),
    )


def timeseries(user_id: int, start_date: date, end_date: date, frame: str, tz: str, metric: str,
               exercises: list[str] | None = None, *, engine: Engine | None = None) -> pd.DataFrame:
    """Long-format chart data: columns period, exercise, value.

    period: first local day of each Daily/Weekly(Mon)/Monthly/Quarterly bucket.
    value: "duration" = minutes (float), "reps" = total reps, "sessions" = count.
    Every period x exercise combination is present (0 when nothing was done),
    so charts have no gaps.
    """
    if frame not in FRAMES:
        raise InvalidFrameError()
    if metric not in METRICS:
        raise InvalidMetricError()
    df, selected = _load(user_id, start_date, end_date, tz, engine, exercises)
    freq = FRAMES[frame]

    periods = pd.period_range(start=start_date, end=end_date, freq=freq)
    names = [name for _, name, _ in selected]
    grid = pd.MultiIndex.from_product([periods, names], names=["period", "exercise"])

    if df.empty:
        values = pd.Series(0, index=grid, dtype="float64")
    else:
        df["period"] = df["local_start"].dt.tz_localize(None).dt.to_period(freq)
        grouped = df.groupby(["period", "exercise"])
        if metric == "sessions":
            values = grouped.size().astype("float64")
        elif metric == "reps":
            values = grouped["rep_count"].sum().astype("float64")
        else:
            values = grouped["duration_s"].sum() / 60.0
        values = values.reindex(grid, fill_value=0.0)

    out = values.rename("value").reset_index()
    out["period"] = out["period"].dt.start_time
    out["value"] = out["value"].round(2) if metric == "duration" else out["value"].astype("int64")
    return out


def per_exercise(user_id: int, start_date: date, end_date: date, tz: str,
                 exercises: list[str] | None = None, *, engine: Engine | None = None) -> pd.DataFrame:
    """One row per (selected) exercise in catalog order, including ones not
    done in the range (zeros, best = NA).

    Columns: exercise, kind, sessions, total_time_s, total_reps (NA for holds),
    best (most reps, or longest hold in seconds), best_unit ("reps"/"seconds").
    """
    df, selected = _load(user_id, start_date, end_date, tz, engine, exercises)
    rows = []
    for slug, name, kind in selected:
        part = df[df["exercise_slug"] == slug]
        hold = kind == "hold"
        best = (part["duration_s"].max() if hold else part["rep_count"].max()) if not part.empty else pd.NA
        rows.append({
            "exercise": name, "kind": kind, "sessions": len(part),
            "total_time_s": int(part["duration_s"].sum()),
            "total_reps": pd.NA if hold else int(part["rep_count"].fillna(0).sum()),
            "best": pd.NA if pd.isna(best) else int(best),
            "best_unit": "seconds" if hold else "reps",
        })
    out = pd.DataFrame(rows, columns=["exercise", "kind", "sessions", "total_time_s",
                                      "total_reps", "best", "best_unit"])
    for col in ("total_reps", "best"):
        out[col] = out[col].astype("Int64")
    return out


def sessions_table(user_id: int, start_date: date, end_date: date, tz: str,
                   exercises: list[str] | None = None, *, engine: Engine | None = None) -> pd.DataFrame:
    """Workout history for display/export, newest first, times in local time."""
    df, _ = _load(user_id, start_date, end_date, tz, engine, exercises)
    df = df.sort_values(["started_at", "id"], ascending=False)
    out = pd.DataFrame({
        "ID": df["id"].astype("int64"),
        "Date": df["local_date"],
        "Start": df["local_start"].dt.strftime("%H:%M"),
        "End": df["local_end"].dt.strftime("%H:%M"),
        "Exercise": df["exercise"],
        "Level": df["level"],
        "Duration": df["duration_s"].map(format_duration),
        "Duration (s)": df["duration_s"],
        "Reps": df["rep_count"],
        "Form score": df["form_score"],
        "Notes": df["notes"].fillna(""),
    })
    return out.reset_index(drop=True)


def export_csv(df: pd.DataFrame) -> bytes:
    """CSV bytes, UTF-8 with BOM so Excel shows non-English text correctly."""
    return df.to_csv(index=False).encode("utf-8-sig")
