"""Home (everyone): hero with calls to action, this week's numbers for logged-in
users, "How it works" in three steps, the feature grid with Free/Premium badges
and a footer."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import streamlit as st

from config import IMAGES_DIR, SUPPORT_EMAIL
from frontend import data_cache, nav, ui
from frontend.auth_helpers import current_user
from frontend.messages import safe_call

# (icon, title, text, plan, nav key)
FEATURES = [
    (":material/fitness_center:", "Exercises", "Push-ups, lunges and planks with tips, tutorial videos, "
     "level targets and a live timer.", "Premium", "exercises"),
    (":material/videocam:", "Virtual Coach", "Turn on your webcam: TrackiT counts reps or hold time, "
     "checks your form and gives you a score.", "Premium", "exercises"),
    (":material/accessibility_new:", "Posture Fixer", "Calibrate your best sitting posture and get a "
     "nudge when you slouch or lean.", "Premium", "posture"),
    (":material/monitoring:", "Dashboard", "Streaks, personal bests, charts and your weekly posture "
     "summary, with CSV export.", "Premium", "dashboard"),
    (":material/forum:", "Coach chat", "Ask TrackiT Coach about technique, plans or food. It knows "
     "your progress.", "Premium", "chat"),
    (":material/video_call:", "Meetings", "Book a 30-minute call with a coach, shown in your own "
     "timezone.", "Premium", "meetings"),
    (":material/menu_book:", "Blogs & videos", "Trusted articles, form videos and healthy recipes, "
     "Indian meals included.", "Free", "blogs"),
    (":material/groups:", "Community", "Why people use TrackiT, answers to common questions and how "
     "to reach us.", "Free", "community"),
]

STEPS = [
    (":material/fitness_center:", "Pick an exercise", "Choose a push-up, lunge or plank and your level. "
     "TrackiT shows the target for you."),
    (":material/videocam:", "Train on camera", "Stand side-on to your webcam. The Virtual Coach counts "
     "every rep and checks your form live."),
    (":material/trending_up:", "See your progress", "Save the workout and watch your streak, personal "
     "bests and form score grow."),
]


def _hero(user) -> None:
    with st.container(key="hero"):
        text, visual = st.columns([1.25, 1], gap="large", vertical_alignment="center")
        with text:
            st.markdown(":orange-badge[:material/bolt: Your AI workout coach]")
            st.title("Train smarter at home, with a coach that watches your form", anchor=False)
            st.markdown("TrackiT counts your reps, scores your form and keeps your posture in check, "
                        "using just your webcam.")
            with st.container(horizontal=True, gap="small", wrap=True):
                if user is None:
                    ui.cta_link("account", "Start free", icon=":material/arrow_forward:")
                    ui.secondary_link("about", "How TrackiT works", icon=":material/info:")
                elif user.access_level == "premium":
                    ui.cta_link("exercises", "Start a workout", icon=":material/play_arrow:")
                    ui.secondary_link("dashboard", "Open your dashboard", icon=":material/monitoring:")
                else:
                    ui.cta_link("account", "See Premium", icon=":material/star:",
                                query={nav.ACCOUNT_SECTION_PARAM: "plan"})
                    ui.secondary_link("blogs", "Read the blogs", icon=":material/menu_book:")
        with visual:
            st.image(str(IMAGES_DIR / "bgAi.webp"), width="stretch",
                     alt="A person training at home next to a holographic AI workout coach")


def _week_stats(user) -> None:
    """Streak and this week's numbers (Monday to today in the user's timezone)."""
    today = datetime.now(ZoneInfo(user.timezone)).date()
    week_start = today - timedelta(days=today.weekday())
    ok, s = safe_call(data_cache.summary, user.id, week_start, today, user.timezone, None)
    if not ok:
        return
    ui.section(f"Welcome back, {user.username}", "Your week so far (Monday to today).",
               ":material/waving_hand:")
    days = "day" if s.current_streak == 1 else "days"
    ui.stat_row([
        {"label": "Current streak", "value": f"{s.current_streak} {days}",
         "icon": ":material/local_fire_department:",
         "help": "Consecutive days with a workout, up to today."},
        {"label": "Workouts this week", "value": s.total_sessions, "icon": ":material/event_available:"},
        {"label": "Active time this week", "value": ui.active_time(s.total_active_s),
         "icon": ":material/timer:"},
    ])


def _how_it_works() -> None:
    ui.section("How it works", "Three steps, no equipment, no wearables.", ":material/route:")
    ui.step_list(STEPS)


def _features() -> None:
    ui.section("Everything in TrackiT", "Start free; Premium unlocks the coach.", ":material/apps:")
    for start in range(0, len(FEATURES), 4):
        for col, (icon, title, text, plan, key) in zip(st.columns(4), FEATURES[start:start + 4]):
            with col:
                ui.feature_card(title, text, icon=icon, plan=plan, link_key=key)


def _footer() -> None:
    st.divider()
    brand, explore, contact = st.columns([2, 1, 1])
    with brand:
        st.markdown("**TrackiT**")
        st.caption("Your AI workout coach. Video is analysed live and never stored.")
    with explore:
        st.markdown("**Explore**")
        nav.link("about", "About TrackiT")
        if nav.available("community"):
            nav.link("community", "Community")
        nav.link("account", "Your account" if nav.available("dashboard") else "Log in / Sign up")
    with contact:
        st.markdown("**Contact**")
        st.markdown(f":material/mail: [{SUPPORT_EMAIL}](mailto:{SUPPORT_EMAIL})")
    st.caption(f"© {date.today().year} TrackiT")


def run():
    user = current_user()
    _hero(user)
    st.space("medium")
    if user is not None:
        _week_stats(user)
        st.space("medium")
    _how_it_works()
    st.space("medium")
    _features()
    _footer()


if __name__ == "__main__":
    run()
