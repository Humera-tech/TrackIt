"""Posture Fixer (Premium): live desk-posture monitoring with calibration, gentle
alerts, saved sessions and a weekly summary. Video is never saved."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

import streamlit as st

from backend import posture_service
from backend.pose import ISSUE_LABELS, PostureAnalyser
from backend.timeutils import format_duration, to_local
from config import POSTURE_TOAST_EVERY_S, POSTURE_UPLOAD_CALIBRATION_S
from frontend import data_cache
from frontend.auth_helpers import require_premium
from frontend.messages import safe_call, toast_after_rerun
from frontend.pose_runtime import (
    GREEN, GREY, MAX_UPLOAD_MB, ORANGE, RED, LiveAnalysis, PoseDetector, draw_outline, draw_panel,
    draw_skeleton, iter_video_frames, rtc_configuration, show_unavailable,
)
from frontend import ui
from frontend.ui import info_callout, page_header

log = logging.getLogger("trackit.posture")

PRIVACY_NOTE = ":material/lock: Video is processed live and never saved."
LEAVE_WARNING = "Press STOP before leaving this page, or the session won't be saved."
TOAST_EVERY_S = POSTURE_TOAST_EVERY_S
UPLOAD_CALIBRATION_S = POSTURE_UPLOAD_CALIBRATION_S  # uploaded videos: the first seconds are the baseline

# Session keys (all start with "posture_" and are cleared on logout).
K_LIVE, K_PLAYING, K_DRAFT = "posture_live", "posture_playing", "posture_draft"
K_LAST_TOAST, K_SUMMARY = "posture_last_toast", "posture_summary"

STATUS_COLOURS = {"good": GREEN, "warning": ORANGE, "bad": RED}
STATUS_TEXT = {
    "uncalibrated": "Sit up straight, then press Calibrate",
    "not_visible": "Move so your head and shoulders are in view",
    "good": "Good posture",
    "warning": "Check your posture",
    "bad": "Fix your posture",
}

# status -> (pill text, chip tone); the pill shows an icon and words, not just a colour.
STATUS_PILL = {"good": ("Good", "good"), "warning": ("Warning", "warn"), "bad": ("Bad", "bad")}
STEPS = [
    (":material/videocam:", "Position the camera", "Press START. Head and shoulders in view."),
    (":material/my_location:", "Calibrate", "Sit up straight, then press Calibrate."),
    (":material/monitor_heart:", "Monitor", "Start monitoring; finish to save the session."),
]
TIP_ICONS = {"slouching": ":material/airline_seat_recline_normal:", "head_forward": ":material/face:",
             "shoulders_uneven": ":material/balance:"}

TIPS = {
    "slouching": [
        "Sit all the way back so the chair supports your lower back; add a small cushion if needed.",
        "Keep your feet flat on the floor with your knees at about hip height.",
        "Every 30 minutes, stand up and roll your shoulders back a few times.",
    ],
    "head_forward": [
        "Raise your screen so the top is at eye level, about an arm's length away.",
        "Do chin tucks: gently draw your chin straight back, hold 5 seconds, repeat 10 times.",
        "Increase the text size instead of leaning in to read.",
    ],
    "shoulders_uneven": [
        "Keep your mouse close to the keyboard so one arm isn't reaching out.",
        "Rest both forearms evenly on the desk or armrests; don't lean on one elbow.",
        "Avoid holding your phone between your ear and shoulder; use a headset.",
    ],
}


# ---- drawing ----------------------------------------------------------------
def _draw(frame, pose, state) -> None:
    if state is None:
        return
    colour = STATUS_COLOURS.get(state.status, GREY)
    draw_outline(frame, colour)
    draw_skeleton(frame, pose, colour)
    lines = [STATUS_TEXT.get(state.status, state.status)]
    if state.issue_label and state.status in ("warning", "bad"):
        lines.append(state.issue_label)
    if state.score is not None:
        lines.append(f"Score {state.score:.0f}%")
    draw_panel(frame, lines, colour)


# ---- saving -----------------------------------------------------------------
def _events_to_inputs(events, to_datetime) -> list[posture_service.EventInput]:
    return [posture_service.EventInput(ts=to_datetime(e.t), issue=e.issue, severity=e.severity) for e in events]


def _save(user, draft, ended_at: datetime, state, events) -> None:
    ok, saved = safe_call(posture_service.save_posture_session, draft, ended_at,
                          state.good_seconds, state.alerts, events, state.score)
    if not ok:
        return
    data_cache.clear_stats_cache()
    issues = [e.issue for e in saved.events]
    st.session_state[K_SUMMARY] = {
        "duration_s": saved.duration_s, "score": saved.score, "good_seconds": saved.good_seconds,
        "alerts": saved.alerts_count,
        "top_issue": max(set(issues), key=issues.count) if issues else None,
    }
    toast_after_rerun("Posture session saved!", icon=":material/check_circle:")


def _finish_live(user, live: LiveAnalysis) -> None:
    draft = st.session_state.pop(K_DRAFT, None)
    if draft is None:
        return
    state, events = live.with_lock(lambda a: (a.state, list(a.events)))
    if state is None or state.tracked_seconds <= 0:
        st.session_state[K_SUMMARY] = {"empty": True}
        return
    to_dt = lambda t: datetime.fromtimestamp(t, timezone.utc)  # live analyser time = time.time()
    _save(user, draft, datetime.now(timezone.utc), state, _events_to_inputs(events, to_dt))


# ---- live -------------------------------------------------------------------
def _status_pill(state) -> None:
    """Good / Warning / Bad pill with an icon, plus what to fix."""
    if state.status in STATUS_PILL:
        text, tone = STATUS_PILL[state.status]
        detail = state.issue_label if state.status != "good" and state.issue_label else STATUS_TEXT[state.status]
        ui.chips([(f"{text}: {detail}", tone)])
    else:
        ui.chips([(STATUS_TEXT.get(state.status, state.status), "neutral")])


@st.fragment(run_every=1)
def _live_panel() -> None:
    live: LiveAnalysis | None = st.session_state.get(K_LIVE)
    if live is None:
        return
    snap = live.snapshot()
    if snap["error"]:
        info_callout("Pose detection stopped working. Please stop the camera and try again.", "error")
        return
    state = snap["state"]
    if state is None:
        st.caption(":material/hourglass_empty: Waiting for the camera…")
        return
    _status_pill(state)
    if st.session_state.get(K_DRAFT) is None:
        return
    score = state.score
    st.progress(0.0 if score is None else min(max(score / 100, 0.0), 1.0),
                text="Posture score: waiting…" if score is None else f"Posture score: **{score:.0f}%**")
    ui.stat_row([
        {"label": "Good-posture time", "value": format_duration(state.good_seconds), "icon": ":material/timer:"},
        {"label": "Alerts", "value": state.alerts, "icon": ":material/notifications:"},
    ])
    if state.status == "bad":
        now = time.time()
        if now - st.session_state.get(K_LAST_TOAST, 0.0) >= TOAST_EVERY_S:
            st.session_state[K_LAST_TOAST] = now
            st.toast(f"Gentle reminder: {state.feedback or 'sit up straight'}", icon=":material/accessibility_new:")


def _live(user) -> None:
    if show_unavailable(live=True, key="posture_live"):
        return
    import av
    from streamlit_webrtc import WebRtcMode, webrtc_streamer

    was_playing = bool(st.session_state.get(K_PLAYING))
    live: LiveAnalysis | None = st.session_state.get(K_LIVE)
    if live is None or (not was_playing and live.frames):
        live = LiveAnalysis(PostureAnalyser())
        st.session_state[K_LIVE] = live

    def on_frame(frame):  # worker thread: no st.* calls
        image = frame.to_ndarray(format="bgr24")
        return av.VideoFrame.from_ndarray(live.process(image, _draw), format="bgr24")

    stepper_slot = st.container()
    _, middle, _ = st.columns([1, 3, 1])
    with middle:
        ctx = webrtc_streamer(
            key="posture_camera", mode=WebRtcMode.SENDRECV, rtc_configuration=rtc_configuration(st.secrets),
            media_stream_constraints={"video": True, "audio": False},
            video_frame_callback=on_frame, async_processing=True,
        )
    playing = bool(ctx.state.playing)
    calibrated = playing and live.with_lock(lambda a: a.calibrated)
    monitoring = st.session_state.get(K_DRAFT) is not None
    with stepper_slot:
        ui.stepper(STEPS, current=0 if not playing else 2 if calibrated else 1)

    with middle:
        info_callout(LEAVE_WARNING, "warning")
    if not playing:
        with middle:
            st.caption("Press **START** and allow camera access. Your head and shoulders (and ideally "
                       "your hips) should be in view.")
    if playing:
        _, middle, _ = st.columns([1, 3, 1])
        with middle:
            c1, c2, c3 = st.columns(3)
        # One primary action at a time: Calibrate first, then Start monitoring, then Finish.
        if c1.button("Calibrate" if not calibrated else "Re-calibrate", width="stretch",
                     icon=":material/my_location:", type="primary" if not calibrated else "secondary",
                     disabled=monitoring, key="posture_calibrate"):
            ok = live.with_lock(lambda a: a.calibrate(live.latest_pose))
            if ok:
                st.toast("Calibrated! This is your 'sitting straight' posture.", icon=":material/my_location:")
                st.rerun()
            info_callout("I can't see your head and shoulders clearly yet. Adjust the camera and try again.",
                         "warning")
        if c2.button("Start monitoring", type="primary" if calibrated and not monitoring else "secondary",
                     width="stretch", icon=":material/play_arrow:",
                     disabled=not calibrated or monitoring, key="posture_start"):
            ok, draft = safe_call(posture_service.start_posture_session, user.id)
            if ok:
                live.with_lock(lambda a: a.reset_session())
                st.session_state[K_DRAFT] = draft
                st.session_state.pop(K_SUMMARY, None)
                st.rerun()
        if c3.button("Finish & save", width="stretch", icon=":material/save:",
                     type="primary" if monitoring else "secondary", disabled=not monitoring, key="posture_finish"):
            _finish_live(user, live)
            st.rerun()
        with middle:
            _live_panel()
    elif was_playing:  # camera just stopped
        _finish_live(user, live)
        live.close()
        st.session_state[K_PLAYING] = False
        st.rerun()
    st.session_state[K_PLAYING] = playing


# ---- uploaded video ---------------------------------------------------------
def _uploaded(user) -> None:
    if show_unavailable(live=False, key="posture_upload"):
        return
    st.caption(f"No webcam? Upload a clip of yourself at your desk (MP4 or MOV, max {MAX_UPLOAD_MB} MB). "
               f"Sit up straight for the first {UPLOAD_CALIBRATION_S:.0f} seconds: that's used as your baseline.")
    upload = st.file_uploader("Upload a video", type=["mp4", "mov"], key="posture_upload")
    if upload is None:
        return
    if upload.size > MAX_UPLOAD_MB * 1024 * 1024:
        info_callout(f"This video is {upload.size / 1e6:.0f} MB. The limit is {MAX_UPLOAD_MB} MB.", "error")
        return
    if not st.button("Analyse video", type="primary", key="posture_analyse", icon=":material/analytics:"):
        return

    analyser, detector, last_t, fps = PostureAnalyser(), None, 0.0, 30.0
    bar = st.progress(0.0, text="Analysing video…")
    try:
        detector = PoseDetector()
        suffix = ".mov" if upload.name.lower().endswith(".mov") else ".mp4"
        for t, frame, info in iter_video_frames(upload.getvalue(), suffix,
                                                progress=lambda p: bar.progress(p, text="Analysing video…")):
            fps = info.fps
            pose = detector.detect(frame, int(t * 1000))
            if not analyser.calibrated and t >= UPLOAD_CALIBRATION_S:
                if analyser.calibrate(pose):
                    analyser.reset_session()
            analyser.update(pose, t)
            last_t = t
    except Exception:
        log.exception("Posture video analysis failed")
        info_callout("This video couldn't be analysed. Please try another MP4 or MOV file.", "error")
        return
    finally:
        if detector is not None:
            detector.close()
        bar.empty()

    if not analyser.calibrated or analyser.state.tracked_seconds <= 0:
        info_callout(f"I couldn't see your head and shoulders clearly enough, or the video is shorter "
                     f"than {UPLOAD_CALIBRATION_S + 1:.0f} seconds. Please try another clip.", "warning")
        return
    ended = datetime.now(timezone.utc)
    started = ended - timedelta(seconds=last_t + 1.0 / fps)
    ok, draft = safe_call(posture_service.start_posture_session, user.id, started)
    if not ok:
        return
    _save(user, draft, ended, analyser.state,
          _events_to_inputs(analyser.events, lambda t: started + timedelta(seconds=t)))
    st.rerun()


# ---- summaries --------------------------------------------------------------
def _last_summary() -> None:
    summary = st.session_state.get(K_SUMMARY)
    if not summary:
        return
    with st.container(border=True):
        if summary.get("empty"):
            info_callout("Nothing was recorded. Make sure your head and shoulders stay in view.")
        else:
            ui.section("Session summary", None, ":material/task_alt:")
            st.progress(min(max(summary["score"] / 100, 0.0), 1.0),
                        text=f"Posture score: **{summary['score']:.0f}%**")
            ui.stat_row([
                {"label": "Duration", "value": format_duration(summary["duration_s"]), "icon": ":material/timer:"},
                {"label": "Good-posture time", "value": format_duration(summary["good_seconds"]),
                 "icon": ":material/check_circle:"},
                {"label": "Alerts", "value": summary["alerts"], "icon": ":material/notifications:"},
            ])
            if summary["top_issue"]:
                st.caption(f"Most common issue: **{ISSUE_LABELS[summary['top_issue']]}**")
        if st.button("Dismiss", key="posture_summary_dismiss", icon=":material/close:"):
            st.session_state.pop(K_SUMMARY, None)
            st.rerun()


def _history(user):
    ok, week = safe_call(data_cache.posture_weekly, user.id, user.timezone)
    ui.section("This week", "Monday to today, in your timezone.", ":material/date_range:")
    if ok:
        ui.stat_row([
            {"label": "Sessions", "value": week.sessions, "icon": ":material/event_available:"},
            {"label": "Total time", "value": format_duration(week.total_seconds), "icon": ":material/timer:"},
            {"label": "Average score", "value": "—" if week.avg_score is None else f"{week.avg_score:.0f}%",
             "icon": ":material/verified:"},
            {"label": "Most common issue", "icon": ":material/report:",
             "value": ISSUE_LABELS.get(week.most_common_issue, "—") if week.most_common_issue else "—"},
        ])

    ok_s, sessions = safe_call(posture_service.recent_posture_sessions, user.id, 5)
    st.space("small")
    with st.container(border=True):
        ui.section("Recent sessions", None, ":material/history:")
        if ok_s and not sessions:
            st.caption("No posture sessions yet. Your saved sessions appear here.")
        for s in sessions or []:
            issues = [e.issue for e in s.events]
            top = ISSUE_LABELS[max(set(issues), key=issues.count)] if issues else "No issues"
            c1, c2, c3, c4 = st.columns([3, 2, 3, 3], vertical_alignment="center")
            c1.markdown(f"{to_local(s.started_at, user.timezone):%d %b %Y, %H:%M}")
            c2.markdown(f":material/timer: {format_duration(s.duration_s)}")
            c3.progress(min(max(s.score / 100, 0.0), 1.0), text=f"Score {s.score:.0f}%")
            c4.markdown(f"{s.alerts_count} alert{'s' if s.alerts_count != 1 else ''} · {top}")
    return week.most_common_issue if ok else None


def _tips(focus: str | None) -> None:
    ui.section("Tips", "Small changes that make good posture easier.", ":material/lightbulb:")
    issues = sorted(TIPS, key=lambda i: i != focus)
    for col, issue in zip(st.columns(len(issues)), issues):
        with col, st.container(border=True, height="stretch"):
            st.markdown(f"#### {TIP_ICONS.get(issue, '')} {ISSUE_LABELS[issue]}")
            if issue == focus:
                st.markdown(":orange-badge[:material/flag: Your most common issue this week]")
            st.markdown("\n".join(f"- {tip}" for tip in TIPS[issue]))


def app():
    user = require_premium(key="guard_posture")
    if user is None:
        return
    page_header("Posture Fixer", "TrackiT watches how you sit and gives you a gentle nudge when you've been "
                "slouching for a while.", ":material/accessibility_new:")
    st.caption(PRIVACY_NOTE)

    _last_summary()
    sources = {"camera": ":material/videocam: Live camera", "upload": ":material/upload_file: Upload a video"}
    mode = st.segmented_control("Video source", list(sources), format_func=sources.get, default="camera",
                                required=True, key="posture_mode", label_visibility="collapsed")
    with st.container(border=True):
        if mode == "upload":
            _uploaded(user)
        else:
            _live(user)
    st.space("medium")
    focus = _history(user)
    st.space("medium")
    _tips(focus)


if __name__ == "__main__":
    app()
