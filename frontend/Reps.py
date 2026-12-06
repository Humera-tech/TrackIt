"""Reps (Premium): every exercise on one page, one compact row each.

Same flow as the single exercise pages (Start -> End -> Save / Discard -> result);
the timer state is shared with those pages for the same exercise.
"""
import streamlit as st

from frontend import data_cache, nav, ui
from frontend.auth_helpers import require_premium
from frontend.exercises import EXERCISES, LEVELS, _best_text, kind_md, short_target, workout_tracker
from frontend.messages import safe_call

PREFIX = "reps_"  # keeps widget keys distinct from the single exercise pages


def app():
    user = require_premium(key="guard_reps")
    if user is None:
        return

    ui.page_header("Reps", "Log any exercise from one page. Your level sets the target for each one.",
                   ":material/format_list_numbered:")
    level = st.segmented_control("Your level", LEVELS, default=LEVELS[0], required=True, key="reps_level",
                                 help="Sets the target shown for each exercise and is saved with each workout")
    level = level or LEVELS[0]
    ok, bests = safe_call(data_cache.personal_bests, user.id)
    best_by_slug = {b.exercise_slug: b for b in bests} if ok else {}

    for slug, ex in EXERCISES.items():
        with st.container(border=True):
            info, tracker = st.columns([1.2, 2], vertical_alignment="center", gap="medium")
            with info:
                st.markdown(f"**{nav.EXERCISE_ICONS.get(slug, '')} {ex['name']}** {kind_md(slug)}")
                best = best_by_slug.get(slug)
                st.caption(f":material/flag: {short_target(slug, level)} · :material/emoji_events: "
                           + (_best_text(best) if best else "no best yet"))
            with tracker:
                workout_tracker(user, slug, level, widget_prefix=PREFIX, compact=True)

    st.caption("Want the video, form cues and the Virtual Coach? Open an exercise from the hub.")
    nav.link("exercises", "All exercises", icon=":material/fitness_center:")


if __name__ == "__main__":
    app()
