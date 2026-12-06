"""Virtual Meetings (Premium): book a 30-minute coach slot, see and cancel meetings.

Layout: a booking card (date picker beside the free-slot pills, then a booking summary
with the topic and the one primary button), upcoming meetings as a timeline of cards,
and past meetings in an expander."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import streamlit as st

from backend import meeting_service as meetings
from config import (
    BOOK_DAYS_AHEAD, COACH_TIMEZONE, MAX_UPCOMING_PER_USER, MEETING_END, MEETING_START, SLOT_MINUTES,
    SUPPORT_EMAIL,
)
from frontend.auth_helpers import require_premium
from frontend.messages import safe_call, toast_after_rerun
from frontend import ui
from frontend.ui import page_header

CONFIRM_KEY = "meeting_confirm_cancel"


def _when(meeting, tz: str) -> str:
    start, end = meetings.meeting_local_times(meeting, tz)
    return f"{start:%a %d %b %Y} · {start:%H:%M}–{end:%H:%M}"


def _intro(tz: str) -> None:
    ui.info_callout(
        f"Coach hours are **{MEETING_START:%H:%M}–{MEETING_END:%H:%M} ({COACH_TIMEZONE})**, every day. "
        f"Times below are in **your timezone ({tz})**; change it on the Account page. "
        f"Book up to {BOOK_DAYS_AHEAD} days ahead, at most {MAX_UPCOMING_PER_USER} upcoming meetings.",
        "info", icon=":material/schedule:")


def _booking(user, upcoming_count: int) -> None:
    tz = user.timezone
    today = datetime.now(ZoneInfo(tz)).date()
    with st.container(border=True):
        ui.section("Book a meeting", f"A free {SLOT_MINUTES}-minute video call with a TrackiT coach.",
                   ":material/event:")
        if upcoming_count >= MAX_UPCOMING_PER_USER:
            ui.info_callout(f"You have {upcoming_count} upcoming meetings, the maximum. Cancel one to book "
                            "another.")
            return

        date_col, slots_col = st.columns([1, 2], gap="large")
        with date_col:
            day = st.date_input("Date", value=today, min_value=today,
                                max_value=today + timedelta(days=BOOK_DAYS_AHEAD), key="meeting_day",
                                format="DD/MM/YYYY")
        with slots_col:
            ok, slots = safe_call(meetings.available_slots, day, tz)
            if not ok:
                return
            if not slots:
                ui.info_callout("No free slots on this day. Please try another date.")
                return
            labels = {f"{s.local_start:%H:%M}": s for s in slots}
            choice = st.pills(f"Free slots on {day:%a %d %b}", list(labels),
                              selection_mode="single", key=f"meeting_slot_{day.isoformat()}")

        with st.container(border=True):
            st.markdown("#### :material/receipt_long: Booking summary")
            if choice is None:
                st.caption("Pick a free slot to see your booking here.")
            else:
                slot = labels[choice]
                st.markdown(f":material/event: **{slot.local_start:%A %d %B}**  \n"
                            f":material/schedule: **{slot.local_start:%H:%M}–{slot.local_end:%H:%M}** ({tz}) · "
                            f"{SLOT_MINUTES} min · video call")
            topic = st.text_input("Topic (optional)", max_chars=meetings.MAX_TOPIC_LENGTH,
                                  placeholder="e.g. Check my plank form", key="meeting_topic")
            if st.button("Confirm booking", type="primary", disabled=choice is None, key="meeting_book",
                         icon=":material/event_available:"):
                slot = labels[choice]
                ok, _ = safe_call(meetings.book_meeting, user.id, slot.coach_date, slot.coach_time, topic)
                if ok:
                    st.session_state.pop("meeting_topic", None)
                    toast_after_rerun(f"Meeting booked for {slot.local_start:%a %d %b, %H:%M}!",
                                      icon=":material/event_available:")
                    st.rerun()


def _upcoming(user, booked) -> None:
    tz = user.timezone
    now = datetime.now(timezone.utc)
    ui.section("Upcoming meetings", None, ":material/event_upcoming:")
    if not booked:
        st.caption("No upcoming meetings yet. Pick a date and a free slot to book one.")
        return
    pending = st.session_state.get(CONFIRM_KEY)
    for m in booked:
        start, end = meetings.meeting_local_times(m, tz)
        started = meetings.meeting_start_utc(m.meeting_date, m.start_time) <= now
        with st.container(border=True):
            date_col, info, action = st.columns([1, 4, 1.4], vertical_alignment="center")
            date_col.markdown(f"### {start:%d}\n{start:%b}", text_alignment="center")
            info.markdown(f"**{start:%A}** · {start:%H:%M}–{end:%H:%M} ({tz})")
            info.caption(f"Topic: {m.topic}" if m.topic else "No topic given")
            if started:
                with action:
                    ui.chips([("In progress", "good")])
                continue
            if pending != m.id:
                if action.button("Cancel", key=f"meeting_cancel_{m.id}", width="stretch",
                                 icon=":material/event_busy:", help=f"Cancel the meeting on {_when(m, tz)}"):
                    st.session_state[CONFIRM_KEY] = m.id
                    st.rerun()
                continue
            ui.info_callout("Cancel this meeting? The slot will be released for others.", "warning")
            yes, no = st.columns(2)
            if yes.button("Yes, cancel it", key=f"meeting_cancel_yes_{m.id}", type="primary", width="stretch"):
                st.session_state.pop(CONFIRM_KEY, None)
                ok, _ = safe_call(meetings.cancel_meeting, user.id, m.id)
                if ok:
                    toast_after_rerun("Meeting cancelled.", icon=":material/event_busy:")
                st.rerun()
            if no.button("Keep it", key=f"meeting_cancel_no_{m.id}", width="stretch"):
                st.session_state.pop(CONFIRM_KEY, None)
                st.rerun()


def _past(user, past) -> None:
    with st.expander(f"Past meetings ({len(past)})", icon=":material/history:"):
        if not past:
            st.caption("Nothing here yet.")
        for m in past:
            line, badge = st.columns([4, 1], vertical_alignment="center")
            line.markdown(f"{_when(m, user.timezone)}" + (f" · _{m.topic}_" if m.topic else ""))
            with badge:
                ui.chips([("Done", "good")] if m.status == "done" else [("Cancelled", "neutral")])


def app():
    user = require_premium(key="guard_meetings")
    if user is None:
        return
    page_header("Virtual Meetings", "Book a 30-minute video call with a TrackiT coach, shown in your own "
                "timezone.", ":material/video_call:")
    _intro(user.timezone)

    ok, all_meetings = safe_call(meetings.list_meetings, user.id)
    if not ok:
        return
    now = datetime.now(timezone.utc)
    booked = [m for m in all_meetings if m.status == "booked"]
    not_started = [m for m in booked if meetings.meeting_start_utc(m.meeting_date, m.start_time) > now]
    past = sorted((m for m in all_meetings if m.status != "booked"),
                  key=lambda m: (m.meeting_date, m.start_time), reverse=True)

    book_col, upcoming_col = st.columns([3, 2], gap="large")
    with book_col:
        _booking(user, len(not_started))
    with upcoming_col:
        _upcoming(user, booked)
        _past(user, past)

    st.caption(f":material/mail: Need help scheduling? Email {SUPPORT_EMAIL}.")


if __name__ == "__main__":
    app()
