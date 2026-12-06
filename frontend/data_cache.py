"""Cached read-only data for pages.

st.cache_data keys each entry on the function arguments, so results are
per user and per filter combination. Call clear_stats_cache() after anything
that changes a user's workouts (save or delete).
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from backend import repositories as repo
from backend import posture_service, stats_service, workout_service
from backend.db import get_session

STATS_TTL = 300      # seconds
CONTENT_TTL = 600


def _key(exercises: tuple[str, ...] | None) -> list[str] | None:
    return list(exercises) if exercises is not None else None


@st.cache_data(ttl=STATS_TTL, show_spinner=False)
def summary(user_id: int, start: date, end: date, tz: str,
            exercises: tuple[str, ...] | None) -> stats_service.Summary:
    return stats_service.summary(user_id, start, end, tz, _key(exercises))


@st.cache_data(ttl=STATS_TTL, show_spinner=False)
def timeseries(user_id: int, start: date, end: date, frame: str, tz: str, metric: str,
               exercises: tuple[str, ...] | None) -> pd.DataFrame:
    return stats_service.timeseries(user_id, start, end, frame, tz, metric, _key(exercises))


@st.cache_data(ttl=STATS_TTL, show_spinner=False)
def per_exercise(user_id: int, start: date, end: date, tz: str,
                 exercises: tuple[str, ...] | None) -> pd.DataFrame:
    return stats_service.per_exercise(user_id, start, end, tz, _key(exercises))


@st.cache_data(ttl=STATS_TTL, show_spinner=False)
def sessions_table(user_id: int, start: date, end: date, tz: str,
                   exercises: tuple[str, ...] | None) -> pd.DataFrame:
    return stats_service.sessions_table(user_id, start, end, tz, _key(exercises))


@st.cache_data(ttl=STATS_TTL, show_spinner=False)
def personal_bests(user_id: int) -> list[workout_service.PersonalBest]:
    return workout_service.personal_bests(user_id)


@st.cache_data(ttl=STATS_TTL, show_spinner=False)
def has_workouts(user_id: int) -> bool:
    return bool(workout_service.recent_workouts(user_id, limit=1))


@st.cache_data(ttl=STATS_TTL, show_spinner=False)
def posture_weekly(user_id: int, tz: str) -> posture_service.WeeklyPostureSummary:
    return posture_service.weekly_summary(user_id, tz)


_STATS_FUNCTIONS = (summary, timeseries, per_exercise, sessions_table, personal_bests, has_workouts,
                    posture_weekly)


def clear_stats_cache() -> None:
    """Forget cached stats (call after saving/deleting a workout or saving a posture session)."""
    for fn in _STATS_FUNCTIONS:
        fn.clear()


# ---- site content (changes only when the seed runs) -------------------------
@st.cache_data(ttl=CONTENT_TTL, show_spinner=False)
def resources(kind: str) -> list[dict]:
    with get_session() as session:
        return [{
            "title": r.title, "url": r.url, "author": r.author, "description": r.description,
            "thumbnail_url": r.thumbnail_url, "views_label": r.views_label,
        } for r in repo.list_resources(session, kind)]


@st.cache_data(ttl=CONTENT_TTL, show_spinner=False)
def faqs() -> list[tuple[str, str]]:
    with get_session() as session:
        return [(f.question, f.answer) for f in repo.list_faqs(session)]
