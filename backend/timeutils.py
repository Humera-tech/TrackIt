"""Small time helpers shared by services and the UI (no Streamlit, no database)."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_local(dt: datetime, tz: str) -> datetime:
    """Convert an aware datetime (normally UTC) to the given IANA timezone."""
    if dt.tzinfo is None:
        raise ValueError("to_local() needs a timezone-aware datetime.")
    return dt.astimezone(ZoneInfo(tz))


def format_duration(seconds: int | float) -> str:
    """75 -> '1:15', 3725 -> '1:02:05' (m:ss, or h:mm:ss from one hour)."""
    total = max(0, int(round(seconds)))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"
