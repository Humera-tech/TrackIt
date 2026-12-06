"""Community Support (any logged-in user): why people use TrackiT, a searchable FAQ
and a feedback card."""
from urllib.parse import quote

import streamlit as st

from config import SUPPORT_EMAIL
from frontend import data_cache, nav, ui
from frontend.auth_helpers import require_login
from frontend.messages import safe_call
from frontend.ui import page_header

# What the app really does (no invented testimonials).
REASONS = [
    (":material/videocam:", "Form feedback from your webcam",
     "The Virtual Coach counts push-up and lunge reps, times your planks, and tells you when your hips "
     "sag or your chest drops, with a form score for every session."),
    (":material/accessibility_new:", "Better posture at your desk",
     "Posture Fixer learns how you sit when you're sitting straight and alerts you when you slouch, "
     "push your head forward or drop a shoulder for more than a few seconds."),
    (":material/trending_up:", "Progress you can see",
     "Every workout is saved. The Dashboard shows your streaks, personal bests, form scores and "
     "weekly posture summary, and you can download it all as CSV."),
    (":material/forum:", "A coach to ask anytime",
     "TrackiT Coach answers questions about technique, plans and food (Indian meals included) "
     "using your own numbers. Premium members can also book a call with a human coach."),
]


def _matches(query: str, question: str, answer: str) -> bool:
    words = query.lower().split()
    text = f"{question} {answer}".lower()
    return all(w in text for w in words)


def _faq() -> None:
    ui.section("Frequently asked questions", None, ":material/help:")
    ok, faqs = safe_call(data_cache.faqs)
    if not ok:
        return
    if not faqs:
        st.caption(f"No FAQs yet. Email {SUPPORT_EMAIL} with your question.")
        return
    query = st.text_input("Search the FAQ", placeholder="e.g. camera, password, Premium",
                          icon=":material/search:", live=True, key="faq_search").strip()
    shown = [(q, a) for q, a in faqs if not query or _matches(query, q, a)]
    if query:
        st.caption(f"{len(shown)} of {len(faqs)} questions match “{query}”.")
    if not shown:
        ui.empty_state("No matching questions", f"Try other words, or email us at {SUPPORT_EMAIL}.",
                       icon=":material/search_off:")
    for question, answer in shown:
        with st.expander(question, expanded=bool(query) and len(shown) <= 3):
            st.write(answer)


def _feedback() -> None:
    with st.container(border=True):
        ui.section("Share your feedback", None, ":material/rate_review:")
        st.write("Tried TrackiT? Tell us what works, what doesn't and what you'd like next. "
                 "Your feedback shapes the app.")
        subject = quote("TrackiT feedback")
        st.link_button("Email your feedback", f"mailto:{SUPPORT_EMAIL}?subject={subject}",
                       icon=":material/mail:", type="primary", width="stretch")
        st.caption(SUPPORT_EMAIL)
    with st.container(border=True):
        ui.section("Still need help?", None, ":material/support_agent:")
        st.write("Premium members can book a free 30-minute call with a coach.")
        nav.link("meetings", "Go to Virtual Meetings", icon=":material/video_call:")


def app():
    if require_login(key="guard_community") is None:
        return

    page_header("Community", "Why people use TrackiT, answers to common questions, and how to reach us.",
                ":material/groups:")
    st.write("TrackiT is built for people who train at home and want to know they're doing it right, "
             "whether you're new to fitness or already training.")

    ui.section("Why people use TrackiT", None, ":material/favorite:")
    for col, (icon, title, text) in zip(st.columns(len(REASONS)), REASONS):
        with col, st.container(border=True, height="stretch"):
            st.markdown(f"#### {icon} {title}")
            st.write(text)

    st.space("medium")
    faq_col, side_col = st.columns([2, 1], gap="large")
    with faq_col:
        _faq()
    with side_col:
        _feedback()


if __name__ == "__main__":
    app()
