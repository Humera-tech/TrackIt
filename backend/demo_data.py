"""Development-only demo workouts, so the Dashboard has something to show.

Creates a realistic-looking history: workouts on most days with a few gaps
(including one 3-day break), all five exercises, morning or evening sessions
in the user's timezone, and steady progress (more reps, longer holds, harder
levels) over time. Never called unless the demo flag is on (see seed.py).
"""
from __future__ import annotations

import random
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from backend import repositories as repo
from backend.db import get_session
from backend.models import LEVELS

# Starting / final ability for each exercise (reps for "reps", seconds for "hold").
_PROGRESS = {
    "push_ups":       ("reps", 6, 28),
    "forward_lunges": ("reps", 10, 46),
    "reverse_lunges": ("reps", 10, 44),
    "full_plank":     ("hold", 20, 110),
    "elbow_plank":    ("hold", 25, 120),
}
_SECONDS_PER_REP = {"push_ups": 2.2, "forward_lunges": 2.8, "reverse_lunges": 3.0}


def _level_for(progress: float) -> str:
    return LEVELS[0] if progress < 0.35 else LEVELS[1] if progress < 0.75 else LEVELS[2]


def generate_demo_workouts(user_id: int, days: int = 60, *, session: Session | None = None,
                           seed: int | None = 42) -> int:
    """Add demo workouts for the last `days` days. Returns how many were added.

    Pass `session` to join an open transaction (as seed.py does); otherwise one
    is opened and committed here. `seed` makes the history reproducible.
    """
    if session is None:
        with get_session() as own_session:
            return generate_demo_workouts(user_id, days, session=own_session, seed=seed)

    user = repo.get_user_by_id(session, user_id)
    if user is None:
        raise ValueError(f"No user with id {user_id}.")
    rng = random.Random(seed)
    tz = ZoneInfo(user.timezone)
    now = datetime.now(timezone.utc)
    today = now.astimezone(tz).date()

    # One planned 3-day break somewhere in the middle, plus ~15% random rest days.
    break_start = rng.randint(days // 3, max(days // 3, 2 * days // 3))
    rest_days = set(range(break_start, break_start + 3))

    added = 0
    for offset in range(days, -1, -1):            # oldest -> today
        index = days - offset                     # 0 .. days
        if index in rest_days or rng.random() < 0.15:
            continue
        progress = index / max(days, 1)
        day = today - timedelta(days=offset)
        hour = rng.choice([6, 7, 7, 8, 18, 19, 20])
        clock = datetime.combine(day, time(hour, rng.randint(0, 50)), tzinfo=tz)

        for slug in rng.sample(list(_PROGRESS), k=rng.randint(1, 3)):
            kind, low, high = _PROGRESS[slug]
            ability = low + (high - low) * progress
            value = max(1, round(ability * rng.uniform(0.85, 1.12)))
            if kind == "reps":
                duration = max(5, round(value * _SECONDS_PER_REP[slug] * rng.uniform(0.9, 1.2)))
                reps = value
            else:
                duration, reps = value, None
            started = clock.astimezone(timezone.utc)
            ended = started + timedelta(seconds=duration)
            if ended >= now:                      # don't invent the future
                break
            repo.add_workout_session(session, user_id, slug, _level_for(progress), started, ended,
                                     rep_count=reps)
            added += 1
            clock += timedelta(seconds=duration + rng.randint(60, 180))  # rest between sets
    return added
