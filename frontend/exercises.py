"""Exercises: the hub, the shared exercise page and the workout card
(data lives in backend/catalog.py; pages are registered in frontend/nav.py).

hub()                 cards for every exercise (kind, level targets, your best)
exercise_page(slug)   two columns: video, tips and form cues | workout card
                      (big timer, Start/End, then the save card); a Virtual Coach tab
workout_tracker()     the workout card; Reps.py uses it in compact rows

Flow (manual): Start -> live timer -> End -> Save / Discard -> result badges.
Flow (Virtual Coach, see virtual_coach.py): camera or uploaded video -> the same
Save / Discard form, pre-filled with reps or hold time and a form score.

Session keys per exercise (cleared on logout, see auth_helpers.TIMER_SUFFIXES):
  {slug}_start_time / {slug}_end_time   UTC datetimes of the manual timer
  {slug}_timer_level                    level locked when Start was pressed
  {slug}_last_save                      result of the last save, for the badges
  {slug}_confirm_delete                 id of the workout awaiting delete confirm
  {slug}_coach_live / _coach_playing / _coach_pending   Virtual Coach state
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

import streamlit as st

from backend import workout_service
from backend.catalog import EXERCISES, LEVELS  # noqa: F401  (re-exported for Reps.py)
from backend.models import User
from backend.timeutils import format_duration, to_local
from frontend import data_cache, nav, ui
from frontend.auth_helpers import require_premium
from frontend.data_cache import clear_stats_cache
from frontend.messages import safe_call, toast_after_rerun

_STATUS_CHIP = {   # target_status -> (label, chip tone)
    "below": ("Below target", "warn"),
    "within": ("On target", "good"),
    "above": ("Above target", "good"),
}
KIND_LABELS = {"reps": (":material/repeat:", "Reps"), "hold": (":material/timer:", "Hold")}


def target_text(slug: str, level: str) -> str:
    """Human-readable target for an exercise at a level."""
    ex = EXERCISES[slug]
    low, high = ex["targets"][level]
    if ex["kind"] == "hold":
        if low >= 60 and high >= 60 and low % 60 == 0 and high % 60 == 0:
            return f"Hold the plank for {low // 60}-{high // 60} minutes."
        return f"Hold the plank for {low}-{high} seconds."
    text = f"You should perform {low}-{high} {ex['unit']}"
    if ex.get("per_leg"):
        text += f" ({low // 2}-{high // 2} per leg)"
    return text + "."


def short_target(slug: str, level: str) -> str:
    """Compact target, e.g. '5-10 reps' or '1-2 min'."""
    ex = EXERCISES[slug]
    low, high = ex["targets"][level]
    if ex["kind"] == "reps":
        return f"{low}-{high} reps"
    if low % 60 == 0 and high % 60 == 0:
        return f"{low // 60}-{high // 60} min"
    return f"{low}-{high} s"


def kind_md(slug: str) -> str:
    """Inline badge for the exercise kind (icon + text)."""
    icon, label = KIND_LABELS[EXERCISES[slug]["kind"]]
    return f":gray-badge[{icon} {label}]"


def _best_text(best) -> str:
    return format_duration(best.value) if best.unit == "seconds" else f"{best.value} reps"


def _keys(slug: str) -> dict[str, str]:
    names = ("start_time", "end_time", "timer_level", "last_save", "confirm_delete",
             "coach_live", "coach_playing", "coach_pending")
    return {name: f"{slug}_{name}" for name in names}


def _clear_timer(slug: str) -> None:
    k = _keys(slug)
    st.session_state[k["start_time"]] = None
    st.session_state[k["end_time"]] = None
    st.session_state.pop(k["timer_level"], None)


def level_locked(slug: str) -> bool:
    """True while a manual timer or a coach session for this exercise is in progress
    or waiting to be saved: the level can't change then."""
    k = _keys(slug)
    return (st.session_state.get(k["start_time"]) is not None
            or bool(st.session_state.get(k["coach_playing"]))
            or st.session_state.get(k["coach_pending"]) is not None)


# ---- live timer -------------------------------------------------------------
@st.fragment(run_every=1)
def _live_elapsed(slug: str, name: str, tz: str) -> None:
    """Only this small block reruns every second while the timer is running."""
    k = _keys(slug)
    start = st.session_state.get(k["start_time"])
    if start is None or st.session_state.get(k["end_time"]) is not None:
        return
    elapsed = (datetime.now(timezone.utc) - start).total_seconds()
    st.metric("In progress", format_duration(elapsed), icon=":material/radio_button_checked:",
              help=f"{name} started at {to_local(start, tz):%H:%M:%S} ({tz})")


# ---- save / discard (shared by the manual timer and the Virtual Coach) -------
def _previous_best(user_id: int, slug: str) -> int | None:
    ok, bests = safe_call(workout_service.personal_bests, user_id)
    if not ok:
        return None
    return next((b.value for b in bests if b.exercise_slug == slug), None)


def save_workout_form(user: User, slug: str, level: str, start: datetime, end: datetime, *,
                      form_key: str, on_finish: Callable[[], None],
                      reps_default: int | None = None, form_score: float | None = None,
                      source: str = "timer") -> None:
    """Save / Discard form for a finished workout. `on_finish` clears whatever
    produced it (timer keys or coach result) after Save or Discard."""
    ex = EXERCISES[slug]
    k = _keys(slug)
    duration = (end - start).total_seconds()

    with st.form(form_key, border=True):
        st.markdown(f"#### :material/save: Save this {ex['name']} workout")
        st.markdown(f":gray-badge[{level}]"
                    + (" :blue-badge[:material/videocam: Virtual Coach]" if source != "timer" else ""))
        st.caption(f"{to_local(start, user.timezone):%H:%M:%S} → {to_local(end, user.timezone):%H:%M:%S} "
                   f"({user.timezone}) · duration **{format_duration(duration)}**")
        reps = None
        if ex["kind"] == "reps":
            default = reps_default if reps_default is not None else int(ex["targets"][level][0])
            reps = st.number_input("Reps completed", min_value=0, max_value=1000, step=1,
                                   value=int(default), key=f"{form_key}_reps")
        else:
            st.markdown(f"Hold time: **{format_duration(duration)}** (your result)")
        if form_score is not None:
            st.markdown(f"Form score: **{form_score:.0f}%**")
        notes = st.text_area("Notes (optional)", max_chars=workout_service.MAX_NOTES_LENGTH,
                             key=f"{form_key}_notes", height=80)
        save_col, discard_col = st.columns(2)
        save = save_col.form_submit_button("Save", type="primary", icon=":material/save:", width="stretch")
        discard = discard_col.form_submit_button("Discard", icon=":material/delete:", width="stretch",
                                                 help="Discard this result without saving")

    if discard:
        on_finish()
        toast_after_rerun("Workout discarded.", icon=":material/delete:")
        st.rerun()
    if not save:
        return

    previous_best = _previous_best(user.id, slug)
    ok, workout = safe_call(workout_service.save_workout, user.id, slug, level, start, end,
                            rep_count=int(reps) if reps is not None else None, notes=notes,
                            form_score=form_score)
    if not ok:
        return  # error shown; keep the result so the user can retry or discard

    value = workout.duration_s if ex["kind"] == "hold" else workout.rep_count
    ok, status = safe_call(workout_service.target_status, slug, level, value)
    st.session_state[k["last_save"]] = {
        "status": status if ok else None,
        "value": value,
        "unit": "s" if ex["kind"] == "hold" else "reps",
        "new_best": previous_best is not None and value > previous_best,
        "first": previous_best is None,
        "level": level,
        "form_score": workout.form_score,
    }
    on_finish()
    clear_stats_cache()
    toast_after_rerun(f"{ex['name']} workout saved!", icon=":material/check_circle:")
    st.rerun()


def last_save_badges(slug: str) -> None:
    result = st.session_state.get(_keys(slug)["last_save"])
    if not result:
        return
    value = format_duration(result["value"]) if result["unit"] == "s" else f"{result['value']} reps"
    with st.container(border=True):
        st.markdown(f":material/check_circle: **Last saved:** {value} at {result['level']} level")
        items = []
        if result["status"] in _STATUS_CHIP:
            items.append(_STATUS_CHIP[result["status"]])
        if result.get("form_score") is not None:
            score = result["form_score"]
            items.append((f"Form score {score:.0f}%", "good" if score >= 80 else "warn" if score >= 50 else "bad"))
        if result["new_best"]:
            items.append(("New personal best!", "good"))
        elif result["first"]:
            items.append(("First result: your best to beat", "neutral"))
        ui.chips(items)


# ---- manual timer (also used by Reps) ---------------------------------------
def workout_tracker(user: User, slug: str, level: str, widget_prefix: str = "",
                    compact: bool = False) -> None:
    """The workout card: timer, Start/End, then the save form or the last result.
    The level is locked when Start is pressed and that level is saved.
    compact=True (Reps page): one row with a small timer and short button labels."""
    name = EXERCISES[slug]["name"]
    k = _keys(slug)
    st.session_state.setdefault(k["start_time"], None)
    st.session_state.setdefault(k["end_time"], None)
    # Drop timers from older app versions (naive local time).
    if any(st.session_state[k[n]] is not None and st.session_state[k[n]].tzinfo is None
           for n in ("start_time", "end_time")):
        _clear_timer(slug)

    start, end = st.session_state[k["start_time"]], st.session_state[k["end_time"]]
    running = start is not None and end is None
    locked_level = st.session_state.get(k["timer_level"], level)

    def timer() -> None:
        if running:
            _live_elapsed(slug, name, user.timezone)
        elif start is not None and end is not None:
            st.metric("Workout time", format_duration((end - start).total_seconds()), icon=":material/flag:")
        else:
            st.metric("Ready", "0:00", icon=":material/timer:")

    def buttons() -> None:
        with st.container(horizontal=True, gap="small"):
            if st.button("Start", key=f"{widget_prefix}{slug}_start", icon=":material/play_arrow:",
                         # one primary button per screen: compact rows (Reps) keep Start secondary
                         type="primary" if not compact and not running and end is None else "secondary",
                         disabled=running or end is not None, help=f"Start the {name} timer",
                         width="stretch"):
                st.session_state[k["start_time"]] = datetime.now(timezone.utc)
                st.session_state[k["end_time"]] = None
                st.session_state[k["timer_level"]] = level
                st.session_state.pop(k["last_save"], None)
                st.rerun()
            if st.button("End", key=f"{widget_prefix}{slug}_end", icon=":material/stop:",
                         type="primary" if running else "secondary", disabled=not running,
                         help=f"Stop the {name} timer", width="stretch"):
                st.session_state[k["end_time"]] = datetime.now(timezone.utc)
                st.rerun()

    if compact:
        timer_col, button_col = st.columns([1, 1.4], vertical_alignment="center")
        with timer_col:
            timer()
        with button_col:
            buttons()
    else:
        with st.container(key=f"big_timer_{widget_prefix}{slug}", horizontal_alignment="center"):
            timer()
        buttons()

    if start is not None:
        st.caption(f":material/lock: Level locked for this workout: **{locked_level}**")
    if start is not None and end is not None:
        save_workout_form(user, slug, locked_level, start, end,
                          form_key=f"{widget_prefix}{slug}_save_form",
                          on_finish=lambda: _clear_timer(slug))
    elif not running:
        last_save_badges(slug)


# ---- history ----------------------------------------------------------------
def workout_history(user: User, slug: str, widget_prefix: str = "", limit: int = 5) -> None:
    """Personal best plus the last `limit` sessions, each with a confirmed delete."""
    ex = EXERCISES[slug]
    k = _keys(slug)

    ok, bests = safe_call(workout_service.personal_bests, user.id)
    best = next((b for b in bests if b.exercise_slug == slug), None) if ok else None
    best_col, _ = st.columns([1, 2])
    with best_col:
        if best:
            ui.stat_card("Personal best", _best_text(best), icon=":material/emoji_events:",
                         help=f"Set on {to_local(best.achieved_at, user.timezone):%d %b %Y}")
        else:
            st.caption(":material/emoji_events: No personal best yet. Save a workout to set one.")

    ok, recent = safe_call(workout_service.recent_workouts, user.id, limit, slug)
    if not ok:
        return
    if not recent:
        st.caption("No saved sessions yet.")
        return

    st.markdown(f"**Last {len(recent)} session{'s' if len(recent) != 1 else ''}**")
    pending = st.session_state.get(k["confirm_delete"])
    for w in recent:
        with st.container(border=True):
            c_date, c_level, c_dur, c_reps, c_btn = st.columns([3, 2, 2, 2, 1.4], vertical_alignment="center")
            c_date.markdown(f"{to_local(w.started_at, user.timezone):%d %b %Y, %H:%M}")
            c_level.markdown(w.level + (f" · {w.form_score:.0f}%" if w.form_score is not None else ""))
            c_dur.markdown(f":material/timer: {format_duration(w.duration_s)}")
            c_reps.markdown(f"{w.rep_count} reps" if ex["kind"] == "reps" and w.rep_count is not None else "—")
            if pending != w.id:
                if c_btn.button("Delete", key=f"{widget_prefix}{slug}_del_{w.id}", width="stretch",
                                icon=":material/delete:", type="tertiary",
                                help=f"Delete the workout from {to_local(w.started_at, user.timezone):%d %b %Y, %H:%M}"):
                    st.session_state[k["confirm_delete"]] = w.id
                    st.rerun()
                continue
            ui.info_callout("Delete this workout? This can't be undone.", "warning")
            yes, no = st.columns(2)
            if yes.button("Yes, delete", key=f"{widget_prefix}{slug}_del_yes_{w.id}", type="primary",
                          width="stretch"):
                st.session_state.pop(k["confirm_delete"], None)
                ok, _ = safe_call(workout_service.delete_workout, user.id, w.id)
                if ok:
                    clear_stats_cache()
                    toast_after_rerun("Workout deleted.", icon=":material/delete:")
                st.rerun()
            if no.button("Cancel", key=f"{widget_prefix}{slug}_del_no_{w.id}", width="stretch"):
                st.session_state.pop(k["confirm_delete"], None)
                st.rerun()


# ---- hub ----------------------------------------------------------------------
def hub() -> None:
    """Exercises hub (Premium): one card per exercise."""
    user = require_premium(key="guard_exercises")
    if user is None:
        return
    ui.page_header("Exercises", "Pick an exercise. Time it yourself or let the Virtual Coach count it.",
                   ":material/fitness_center:")
    ok, bests = safe_call(data_cache.personal_bests, user.id)
    best_by_slug = {b.exercise_slug: b for b in bests} if ok else {}

    slugs = list(EXERCISES)
    for start in range(0, len(slugs), 3):
        for col, slug in zip(st.columns(3), slugs[start:start + 3]):
            ex = EXERCISES[slug]
            with col, st.container(border=True, height="stretch"):
                st.markdown(f"### {nav.EXERCISE_ICONS.get(slug, '')} {ex['name']}")
                st.markdown(kind_md(slug))
                st.markdown("\n".join(f"- **{level}:** {short_target(slug, level)}" for level in LEVELS))
                best = best_by_slug.get(slug)
                st.markdown(f":material/emoji_events: Your best: **{_best_text(best)}**" if best
                            else ":material/emoji_events: Your best: not set yet")
                ui.cta_link(f"ex_{slug}", f"Open {ex['name']}", icon=":material/arrow_forward:",
                            widget_key=f"cta_hub_{slug}")
    st.space("small")
    ui.info_callout("Prefer one page for everything? The **Reps** page lists every exercise in "
                    "compact rows.", "tip")
    nav.link("reps", "Open Reps", icon=":material/format_list_numbered:")


# ---- full page --------------------------------------------------------------
def _level_bar(slug: str) -> str:
    """Level picker + target, shared by the Workout and Virtual Coach tabs."""
    locked = level_locked(slug)
    left, right = st.columns([2, 3], vertical_alignment="bottom")
    with left:
        level = st.segmented_control(
            "Your level", LEVELS, default=LEVELS[0], required=True, key=f"{slug}_level", disabled=locked,
            help="Locked while a workout is in progress or waiting to be saved." if locked
            else "Sets your target and is saved with the workout.")
    with right:
        st.markdown(f":material/flag: **Target:** {target_text(slug, level or LEVELS[0])}")
    return level or LEVELS[0]


def exercise_page(slug: str) -> None:
    """Draw the full tracker page for one exercise (Premium)."""
    from frontend.virtual_coach import coach_panel  # imported here: optional camera stack

    user = require_premium(key=f"guard_ex_{slug}")
    if user is None:
        return
    ex = EXERCISES[slug]
    name = ex["name"]

    nav.link("exercises", "All exercises", icon=":material/arrow_back:")
    ui.page_header(name, ex["description"], nav.EXERCISE_ICONS.get(slug, ""))
    st.markdown(kind_md(slug))
    level = _level_bar(slug)

    workout_tab, coach_tab = st.tabs([":material/timer: Workout", ":material/videocam: Virtual Coach"],
                                     key=f"{slug}_tabs")
    with workout_tab:
        learn, train = st.columns([1.3, 1], gap="large")
        with learn:
            st.video(ex["tutorial_url"])
            ui.section("Form cues", None, ":material/checklist:")
            for tip in ex["tips"]:
                label, _, rest = tip.partition(":")
                st.markdown(f"- **{label.strip()}:** {rest.strip()}" if rest else f"- {tip}")
        with train, st.container(border=True):
            ui.section("Your workout", f"{level} · {short_target(slug, level)}", ":material/sports_score:")
            workout_tracker(user, slug, level)
    with coach_tab:
        with st.expander(f"How to set up for {name} on camera", icon=":material/info:"):
            st.markdown("\n".join(f"{i}. {step}" for i, step in enumerate(ex["camera_steps"], start=1)))
        coach_panel(user, slug, level)

    st.space("medium")
    with st.container(border=True):
        ui.section("Your history", None, ":material/history:")
        workout_history(user, slug)
