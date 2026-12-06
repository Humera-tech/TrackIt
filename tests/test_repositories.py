"""Behaviour of the repository functions."""
from datetime import date, time

import pytest

from backend import repositories as repo
from tests.conftest import utc


# ---- users ------------------------------------------------------------------
def test_create_and_fetch_user(seeded):
    u = repo.create_user(seeded, "  carol ", "hash", email="Carol@Example.com")
    seeded.commit()
    assert u.id is not None and u.username == "carol" and u.access_level == "free"
    assert u.email == "carol@example.com"
    assert repo.get_user_by_username(seeded, "carol").id == u.id
    assert repo.get_user_by_id(seeded, u.id).username == "carol"
    assert repo.get_user_by_username(seeded, "nobody") is None
    assert repo.get_user_by_id(seeded, 12345) is None


def test_create_user_validates_input(seeded):
    with pytest.raises(ValueError):
        repo.create_user(seeded, "   ", "hash")
    with pytest.raises(ValueError):
        repo.create_user(seeded, "dave", "hash", access_level="gold")


# ---- exercises --------------------------------------------------------------
def test_list_and_get_exercises(seeded):
    slugs = [e.slug for e in repo.list_exercises(seeded)]
    assert slugs == ["push_ups", "forward_lunges", "reverse_lunges", "full_plank", "elbow_plank"]
    ex = repo.get_exercise_by_slug(seeded, "elbow_plank")
    assert ex.kind == "hold" and len(ex.tips) == 5
    assert repo.get_exercise_by_slug(seeded, "burpees") is None


@pytest.mark.parametrize("slug, level, expected", [
    ("push_ups", "Beginner", (5, 10, "reps")),
    ("push_ups", "Advanced", (25, 30, "reps")),
    ("forward_lunges", "Intermediate", (20, 30, "reps")),
    ("reverse_lunges", "Advanced", (40, 50, "reps")),
    ("full_plank", "Intermediate", (45, 60, "seconds")),
    ("elbow_plank", "Advanced", (60, 120, "seconds")),
])
def test_get_level_target_returns_catalog_numbers(seeded, slug, level, expected):
    t = repo.get_level_target(seeded, slug, level)
    assert (t.target_min, t.target_max, t.unit) == expected


def test_get_level_target_unknown_returns_none(seeded):
    assert repo.get_level_target(seeded, "push_ups", "Expert") is None
    assert repo.get_level_target(seeded, "burpees", "Beginner") is None


# ---- workouts ---------------------------------------------------------------
@pytest.fixture
def history(seeded, user):
    """Five workouts across three days and two exercises, plus another user's."""
    rows = [
        ("push_ups",   utc(2026, 1, 1, 8, 0)),
        ("full_plank", utc(2026, 1, 1, 23, 59)),
        ("push_ups",   utc(2026, 1, 2, 0, 0)),
        ("full_plank", utc(2026, 1, 3, 12, 0)),
        ("push_ups",   utc(2026, 1, 5, 7, 30)),
    ]
    for slug, start in rows:
        repo.add_workout_session(seeded, user.id, slug, "Beginner", start, start.replace(second=40))
    other = repo.create_user(seeded, "eve", "hash")
    repo.add_workout_session(seeded, other.id, "push_ups", "Beginner", utc(2026, 1, 2, 9), utc(2026, 1, 2, 9, 1))
    seeded.commit()
    return user


def _starts(sessions):
    return [(s.exercise.slug, s.started_at.day, s.started_at.hour) for s in sessions]


def test_list_sessions_all_for_user_oldest_first(seeded, history):
    result = repo.list_sessions(seeded, history.id)
    assert len(result) == 5  # other user's workout excluded
    assert [s.started_at for s in result] == sorted(s.started_at for s in result)
    assert all(s.duration_s == 40 for s in result)


def test_list_sessions_date_range_is_inclusive_by_day(seeded, history):
    result = repo.list_sessions(seeded, history.id, start=date(2026, 1, 1), end=date(2026, 1, 2))
    assert _starts(result) == [("push_ups", 1, 8), ("full_plank", 1, 23), ("push_ups", 2, 0)]


def test_list_sessions_open_ended_ranges(seeded, history):
    assert len(repo.list_sessions(seeded, history.id, start=date(2026, 1, 3))) == 2
    assert len(repo.list_sessions(seeded, history.id, end=date(2026, 1, 1))) == 2


def test_list_sessions_datetime_bounds_end_exclusive(seeded, history):
    result = repo.list_sessions(seeded, history.id, start=utc(2026, 1, 1, 8, 0), end=utc(2026, 1, 2, 0, 0))
    assert _starts(result) == [("push_ups", 1, 8), ("full_plank", 1, 23)]


def test_list_sessions_filters_by_exercise(seeded, history):
    planks = repo.list_sessions(seeded, history.id, exercise_slug="full_plank")
    assert _starts(planks) == [("full_plank", 1, 23), ("full_plank", 3, 12)]
    combined = repo.list_sessions(seeded, history.id, start=date(2026, 1, 2), exercise_slug="push_ups")
    assert _starts(combined) == [("push_ups", 2, 0), ("push_ups", 5, 7)]


def test_add_workout_session_validation(seeded, user):
    with pytest.raises(ValueError, match="Unknown exercise"):
        repo.add_workout_session(seeded, user.id, "burpees", "Beginner", utc(2026, 1, 1), utc(2026, 1, 1, 0, 1))
    with pytest.raises(ValueError, match="level"):
        repo.add_workout_session(seeded, user.id, "push_ups", "Expert", utc(2026, 1, 1), utc(2026, 1, 1, 0, 1))
    with pytest.raises(ValueError, match="before"):
        repo.add_workout_session(seeded, user.id, "push_ups", "Beginner", utc(2026, 1, 1, 1), utc(2026, 1, 1))


def test_add_workout_session_optional_fields(seeded, user):
    w = repo.add_workout_session(seeded, user.id, "push_ups", "Advanced", utc(2026, 1, 1), utc(2026, 1, 1, 0, 2),
                                 rep_count=27, form_score=0.92, notes="felt strong")
    assert (w.duration_s, w.rep_count, w.form_score, w.notes) == (120, 27, 0.92, "felt strong")


# ---- meetings ---------------------------------------------------------------
def test_meetings_add_list_and_status(seeded, user):
    past = repo.add_meeting(seeded, user.id, date(2026, 1, 1), time(9))
    later = repo.add_meeting(seeded, user.id, date(2026, 2, 1), time(15), topic="Form check")
    soon = repo.add_meeting(seeded, user.id, date(2026, 2, 1), time(10))
    seeded.commit()
    assert later.duration_min == 30 and later.status == "booked"

    assert [m.id for m in repo.list_meetings(seeded, user.id)] == [past.id, soon.id, later.id]
    upcoming = repo.list_meetings(seeded, user.id, upcoming_only=True, today=date(2026, 1, 15))
    assert [m.id for m in upcoming] == [soon.id, later.id]

    assert repo.update_meeting_status(seeded, soon.id, "cancelled").status == "cancelled"
    upcoming = repo.list_meetings(seeded, user.id, upcoming_only=True, today=date(2026, 1, 15))
    assert [m.id for m in upcoming] == [later.id]  # cancelled ones drop out

    assert repo.update_meeting_status(seeded, 99999, "done") is None
    with pytest.raises(ValueError):
        repo.update_meeting_status(seeded, later.id, "postponed")


# ---- content ----------------------------------------------------------------
def test_list_resources(seeded):
    assert len(repo.list_resources(seeded)) == 13
    assert len(repo.list_resources(seeded, "blog")) == 5
    videos = repo.list_resources(seeded, "video")
    assert [v.title for v in videos] == ["Morning Fitness Routine", "Cardio Tips for Beginners", "HIIT Training Guide"]
    assert videos[0].thumbnail_url == "https://img.youtube.com/vi/F5VWHYZnxXc/hqdefault.jpg"
    assert len(repo.list_resources(seeded, "meal")) == 5
    with pytest.raises(ValueError):
        repo.list_resources(seeded, "podcast")


def test_list_faqs_in_display_order(seeded):
    faqs = repo.list_faqs(seeded)
    assert len(faqs) == 7
    assert faqs[0].question == "What is TrackiT?"
    assert [f.sort_order for f in faqs] == list(range(1, 8))


# ---- chat -------------------------------------------------------------------
def test_chat_messages_latest_n_oldest_first(seeded, user):
    for i in range(5):
        repo.add_chat_message(seeded, user.id, "user" if i % 2 == 0 else "assistant", f"msg {i}")
    seeded.commit()
    assert [m.content for m in repo.list_chat_messages(seeded, user.id)] == [f"msg {i}" for i in range(5)]
    assert [m.content for m in repo.list_chat_messages(seeded, user.id, limit=2)] == ["msg 3", "msg 4"]
    with pytest.raises(ValueError):
        repo.add_chat_message(seeded, user.id, "system", "nope")
