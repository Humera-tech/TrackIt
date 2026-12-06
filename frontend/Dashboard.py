"""Dashboard (Premium).

Layout: filter bar in one row (it becomes a collapsible "Filters" expander on narrow
screens, see static/styles.css), a KPI row, the main chart full width, per-exercise
table beside personal bests, the posture section, then the history table + CSV."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from backend.catalog import EXERCISES
from backend.stats_service import export_csv
from backend.timeutils import format_duration, to_local
from frontend import charts, data_cache, nav, ui
from frontend.auth_helpers import require_premium
from frontend.messages import safe_call
from frontend.ui import page_header

log = logging.getLogger("trackit.ui")

FRAMES = ["Daily", "Weekly", "Monthly", "Quarterly"]
METRICS = {"Duration": "duration", "Reps": "reps", "Sessions": "sessions"}
Y_TITLES = {"duration": "Active time (minutes)", "reps": "Reps", "sessions": "Sessions"}
X_TITLES = {"Daily": "Day", "Weekly": "Week starting (Monday)", "Monthly": "Month", "Quarterly": "Quarter"}
NAME_TO_SLUG = {ex["name"]: slug for slug, ex in EXERCISES.items()}


_active_time = ui.active_time


def _filters(tz: str):
    today = datetime.now(ZoneInfo(tz)).date()
    with st.expander("Filters", expanded=True, icon=":material/tune:", key="dash_filters"):
        c1, c3, c4, c5, c6 = st.columns([1.9, 0.9, 1.1, 1, 2.3], vertical_alignment="bottom")
        picked = c1.date_input("Dates", value=(today - timedelta(days=29), today), max_value=today,
                               key="dash_dates", format="DD/MM/YYYY")
        # While the user is picking a range, only the start date is set: use it for both ends.
        start, end = (picked[0], picked[-1]) if isinstance(picked, (tuple, list)) and picked else (today, today)
        frame = c3.selectbox("Time frame", FRAMES, key="dash_frame")
        chart_type = c4.segmented_control("Chart", ["Area", "Bar"], default="Area", required=True,
                                          key="dash_chart") or "Area"
        metric_label = c5.selectbox("Metric", list(METRICS), key="dash_metric")
        names = c6.multiselect("Exercises", list(NAME_TO_SLUG), default=list(NAME_TO_SLUG), key="dash_ex",
                               placeholder="Choose exercises")
    st.caption(f":material/public: Dates and times are in your timezone ({tz}). The current streak always "
               "counts all your workouts up to today.")
    return start, end, frame, chart_type, METRICS[metric_label], names


def _metric_tiles(s) -> None:
    days = lambda n: f"{n} day{'s' if n != 1 else ''}"  # noqa: E731
    cards = [
        {"label": "Current streak", "value": days(s.current_streak), "icon": ":material/local_fire_department:",
         "help": "Consecutive days with a workout up to today (or yesterday, if you haven't trained yet today)."},
        {"label": "Sessions", "value": f"{s.total_sessions}", "icon": ":material/event_available:"},
        {"label": "Active time", "value": _active_time(s.total_active_s), "icon": ":material/timer:"},
        {"label": "Reps", "value": f"{s.total_reps:,}", "icon": ":material/repeat:"},
    ]
    if s.avg_form_score is not None:
        cards.append({"label": "Avg form score", "value": f"{s.avg_form_score:.0f}%", "icon": ":material/verified:",
                      "help": f"Average Virtual Coach form score over {s.scored_sessions} scored "
                              f"session{'s' if s.scored_sessions != 1 else ''}."})
    else:
        cards.append({"label": "Longest streak", "value": days(s.longest_streak),
                      "icon": ":material/emoji_events:"})
    ui.stat_row(cards)
    facts = [f":material/calendar_month: {days(s.active_days)} active",
             f":material/emoji_events: longest streak {days(s.longest_streak)}"]
    if s.favourite_exercise:
        facts.append(f":material/star: favourite: **{s.favourite_exercise}**")
    st.caption("  ·  ".join(facts))


def _chart(data: pd.DataFrame, chart_type: str, metric: str, frame: str) -> None:
    try:
        import plotly.express as px
    except ImportError:  # plotly missing: fall back to Streamlit's own charts
        log.warning("plotly is not installed; using a basic chart instead")
        wide = data.pivot_table(index="period", columns="exercise", values="value", aggfunc="sum")
        colours = [charts.exercise_colour(name) for name in wide.columns]
        (st.area_chart if chart_type == "Area" else st.bar_chart)(wide, stack=True, color=colours or None)
        return

    labels = {"period": X_TITLES[frame], "value": Y_TITLES[metric], "exercise": "Exercise"}
    style = dict(x="period", y="value", color="exercise", labels=labels,
                 color_discrete_map=charts.EXERCISE_COLOURS_BY_NAME)
    if chart_type == "Area":
        fig = px.area(data, **style)
    else:
        fig = px.bar(data, **style)
        fig.update_layout(barmode="stack")
    if frame == "Monthly":
        fig.update_xaxes(dtick="M1", tickformat="%b %Y")
    charts.show(fig)


def _per_exercise_table(df: pd.DataFrame) -> None:
    def best(row):
        if pd.isna(row["best"]):
            return "—"
        return format_duration(row["best"]) if row["best_unit"] == "seconds" else f"{row['best']} reps"

    table = pd.DataFrame({
        "Exercise": df["exercise"],
        "Sessions": df["sessions"],
        "Total time": df["total_time_s"].map(format_duration),
        "Total reps": df["total_reps"].map(lambda v: "—" if pd.isna(v) else f"{int(v):,}"),
        "Best": df.apply(best, axis=1) if not df.empty else [],
    })
    st.dataframe(table, hide_index=True, width="stretch")


def _personal_bests(user, slugs: list[str]) -> None:
    ok, bests = safe_call(data_cache.personal_bests, user.id)
    if not ok:
        return
    bests = [b for b in bests if b.exercise_slug in slugs]
    if not bests:
        st.caption("No personal bests yet for the selected exercises.")
        return
    for b in bests:
        value = format_duration(b.value) if b.unit == "seconds" else f"{b.value} reps"
        # A horizontal container (not columns) so name and value stay on one line on phones too.
        with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
            st.markdown(f"{nav.EXERCISE_ICONS.get(b.exercise_slug, '')} **{b.exercise_name}**  \n"
                        f":gray[{to_local(b.achieved_at, user.timezone):%d %b %Y}]", width="content")
            st.markdown(f"### {value}", width="content")


def _posture_section(user) -> None:
    from backend.pose import ISSUE_LABELS

    with st.container(border=True):
        ui.section("Posture (last 7 days)", None, ":material/accessibility_new:")
        ok, week = safe_call(data_cache.posture_weekly, user.id, user.timezone)
        if not ok:
            return
        if week.sessions == 0:
            st.caption("No posture sessions this week.")
            nav.link("posture", "Open Posture Fixer", icon=":material/arrow_forward:")
            return
        ui.stat_row([
            {"label": "Sessions", "value": week.sessions, "icon": ":material/event_available:"},
            {"label": "Total time", "value": _active_time(week.total_seconds), "icon": ":material/timer:"},
            {"label": "Average score", "icon": ":material/verified:",
             "value": "—" if week.avg_score is None else f"{week.avg_score:.0f}%"},
            {"label": "Most common issue", "icon": ":material/report:",
             "value": ISSUE_LABELS.get(week.most_common_issue, "None") if week.most_common_issue else "None"},
        ])
        st.caption(f"{week.alerts} posture alert{'s' if week.alerts != 1 else ''} this week.")


def _history(user, start, end, tz, slugs) -> None:
    with st.container(border=True):
        ui.section("History", "Every session in the selected range, newest first.", ":material/history:")
        ok, history = safe_call(data_cache.sessions_table, user.id, start, end, tz, slugs)
        if not ok:
            return
        shown = history.copy()
        # Timed workouts have no reps: show a dash instead of Streamlit's grey "None".
        reps = pd.to_numeric(shown["Reps"], errors="coerce")
        shown["Reps"] = reps.map(lambda v: "—" if pd.isna(v) else f"{int(v)}")
        shown["Form score"] = pd.to_numeric(shown["Form score"], errors="coerce")
        st.dataframe(
            shown, hide_index=True, width="stretch",
            column_config={
                "ID": None,             # hidden in the table, kept in the CSV
                "Duration (s)": None,
                "Date": st.column_config.DateColumn("Date", format="ddd DD MMM YYYY"),
                "Exercise": st.column_config.TextColumn("Exercise", width="medium"),
                "Reps": st.column_config.TextColumn("Reps", width="small"),
                "Form score": st.column_config.ProgressColumn(
                    "Form score", min_value=0, max_value=100, format="%.0f%%",
                    help="Virtual Coach form score (empty for timed workouts)"),
                "Notes": st.column_config.TextColumn("Notes", width="large"),
            })
        st.download_button(
            "Download CSV", data=export_csv(history), mime="text/csv", icon=":material/download:",
            file_name=f"trackit_{user.username}_{start:%Y-%m-%d}_{end:%Y-%m-%d}.csv",
        )


def app():
    user = require_premium(key="guard_dashboard")
    if user is None:
        return
    tz = user.timezone
    page_header("Dashboard", "Your progress, streaks, personal bests and posture at a glance.",
                ":material/monitoring:")

    ok, has_any = safe_call(data_cache.has_workouts, user.id)
    if ok and not has_any:
        ui.empty_state("No workouts yet", "Your progress charts appear here once you've saved your first "
                       "workout. Pick an exercise, press Start, then End, then Save.",
                       icon=":material/fitness_center:", link_key="exercises", link_label="Go to Exercises")
        st.space("medium")
        _posture_section(user)
        return

    start, end, frame, chart_type, metric, names = _filters(tz)
    if start > end:
        ui.info_callout("The start date must be on or before the end date.", "error")
        return
    if not names:
        ui.info_callout("Select at least one exercise to see your stats.")
        return
    slugs = tuple(NAME_TO_SLUG[n] for n in names)

    ok, summary = safe_call(data_cache.summary, user.id, start, end, tz, slugs)
    if not ok:
        return
    _metric_tiles(summary)

    if summary.total_sessions == 0:
        ui.empty_state("No workouts in this period", "Try a wider date range or more exercises.",
                       icon=":material/date_range:")
        st.space("medium")
        _posture_section(user)
        return

    with st.container(border=True):
        ui.section(f"{frame} {Y_TITLES[metric].lower()}", None, ":material/bar_chart:")
        ok, series = safe_call(data_cache.timeseries, user.id, start, end, frame, tz, metric, slugs)
        if ok:
            _chart(series, chart_type, metric, frame)

    left, right = st.columns([3, 2])
    with left, st.container(border=True, height="stretch"):
        ui.section("Per exercise", None, ":material/table_chart:")
        ok, per_ex = safe_call(data_cache.per_exercise, user.id, start, end, tz, slugs)
        if ok:
            _per_exercise_table(per_ex)
    with right, st.container(border=True, height="stretch"):
        ui.section("Personal bests", "All-time records for the selected exercises.", ":material/emoji_events:")
        _personal_bests(user, list(slugs))

    _posture_section(user)
    _history(user, start, end, tz, slugs)


if __name__ == "__main__":
    app()
