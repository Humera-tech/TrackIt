"""Virtual Coach on the exercise pages: live camera (streamlit-webrtc) or an
uploaded video, analysed with MediaPipe + backend/pose analysers.

When the camera stops (or a video has been analysed) the result opens the same
Save / Discard form as the manual timer, pre-filled with times, reps or hold
time, and the form score. Video is processed in memory and never saved.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import streamlit as st

from backend.catalog import EXERCISES
from backend.pose import get_analyser
from backend.timeutils import format_duration
from config import COACH_MIN_RESULT_S
from frontend import ui
from frontend.exercises import _keys, last_save_badges, save_workout_form
from frontend.pose_runtime import (
    GREEN, GREY, MAX_UPLOAD_MB, ORANGE, LiveAnalysis, PoseDetector, draw_panel, draw_skeleton,
    iter_video_frames, rtc_configuration, show_unavailable,
)

log = logging.getLogger("trackit.coach")

PRIVACY_NOTE = ":material/lock: Video is processed live and never saved."
LEAVE_WARNING = "Press STOP before leaving this page, or the session won't be saved."
SOURCES = {"camera": ":material/videocam: Live camera", "upload": ":material/upload_file: Upload a video"}
MIN_RESULT_SECONDS = COACH_MIN_RESULT_S


# ---- drawing ----------------------------------------------------------------
def _overlay(kind: str):
    """Frame annotator for the analyser state (runs in the video thread)."""
    def draw(frame, pose, state):
        if state is None:
            return
        colour = GREY if not state.tracking else GREEN if state.good_form else ORANGE
        draw_skeleton(frame, pose, colour)
        headline = (f"Hold {format_duration(state.hold_seconds)}" if kind == "hold"
                    else f"Reps {state.count}")
        lines = [headline]
        if state.form_score is not None:
            lines.append(f"Form {state.form_score:.0f}%")
        lines += list(state.feedback[:2])
        draw_panel(frame, lines, colour)
    return draw


# ---- pending result -> save form --------------------------------------------
def _make_pending(slug: str, level: str, state, started_at: datetime, ended_at: datetime, source: str) -> dict:
    """Turn an analyser result into what the save form needs. For holds the saved
    workout covers the counted hold time (not time spent getting into position)."""
    kind = EXERCISES[slug]["kind"]
    if kind == "hold":
        ended_at = started_at + timedelta(seconds=round(state.hold_seconds))
    return {"start": started_at, "end": ended_at, "level": level, "source": source,
            "reps": state.count if kind == "reps" else None, "hold": state.hold_seconds,
            "form_score": state.form_score, "tracked_frames": state.tracked_frames}


def _pending_result(user, slug: str) -> bool:
    """Show the result + save form if there is one. Returns True if shown."""
    k = _keys(slug)
    pending = st.session_state.get(k["coach_pending"])
    if pending is None:
        return False
    kind = EXERCISES[slug]["kind"]
    with st.container(border=True):
        ui.section("Virtual Coach result", None, ":material/videocam:")
        ui.stat_row([
            {"label": "Hold time" if kind == "hold" else "Reps counted",
             "value": format_duration(pending["hold"]) if kind == "hold" else pending["reps"],
             "icon": ":material/timer:" if kind == "hold" else ":material/repeat:"},
            {"label": "Form score", "icon": ":material/verified:",
             "value": "—" if pending["form_score"] is None else f"{pending['form_score']:.0f}%"},
            {"label": "Frames analysed", "value": pending["tracked_frames"], "icon": ":material/movie:"},
        ])

        def clear():
            st.session_state.pop(k["coach_pending"], None)

        duration = (pending["end"] - pending["start"]).total_seconds()
        if pending["tracked_frames"] == 0 or duration < MIN_RESULT_SECONDS:
            ui.info_callout("Not enough of your body was tracked to record a workout. Make sure your whole "
                            "body is in view (see the set-up tips above) and try again.", "warning")
            if st.button("Dismiss", key=f"{slug}_coach_dismiss", icon=":material/close:"):
                clear()
                st.rerun()
            return True
        save_workout_form(user, slug, pending["level"], pending["start"], pending["end"],
                          form_key=f"{slug}_coach_save_form", on_finish=clear,
                          reps_default=pending["reps"], form_score=pending["form_score"],
                          source=pending["source"])
    return True


# ---- live camera ------------------------------------------------------------
def _form_score_bar(score: float | None) -> None:
    """Form score as a progress bar with the number in the label (not colour alone)."""
    if score is None:
        st.progress(0.0, text="Form score: waiting for a full rep or hold")
    else:
        st.progress(min(max(score / 100, 0.0), 1.0), text=f"Form score: **{score:.0f}%**")


def _idle_panel(kind: str) -> None:
    """What the stats panel shows before the camera starts."""
    st.metric("Hold time" if kind == "hold" else "Reps", "0:00" if kind == "hold" else 0,
              icon=":material/timer:" if kind == "hold" else ":material/repeat:")
    _form_score_bar(None)
    st.markdown("1. Press **START** and allow camera access.\n"
                "2. Stand side-on so your whole body is visible.\n"
                "3. Press **STOP** when you're done to save the result.")


@st.fragment(run_every=1)
def _live_metrics(slug: str, kind: str) -> None:
    """Live stats beside the video: count / hold, form score bar, feedback chips."""
    live: LiveAnalysis | None = st.session_state.get(_keys(slug)["coach_live"])
    if live is None:
        return
    snap = live.snapshot()
    if snap["error"]:
        ui.info_callout("Pose detection stopped working. Please stop the camera and try again.", "error")
        return
    state = snap["state"]
    if state is None:
        st.caption(":material/hourglass_empty: Waiting for the camera…")
        return
    if kind == "hold":
        st.metric("Hold time", format_duration(state.hold_seconds), icon=":material/timer:")
    else:
        st.metric("Reps", state.count, icon=":material/repeat:")
    _form_score_bar(state.form_score)
    chips = [("Body tracked", "good") if state.tracking else ("Step into view", "bad")]
    tone = "good" if state.good_form else "warn"
    chips += [(line, tone) for line in state.feedback]
    ui.chips(chips)


def _live_camera(user, slug: str, level: str) -> None:
    video_col, stats_col = st.columns([2, 1], gap="large")
    with video_col:
        if show_unavailable(live=True, key="coach_live"):
            return
    stats_panel = stats_col.container(border=True, key=f"coach_stats_{slug}")
    stats_panel.markdown("#### :material/insights: Live stats")
    import av
    from streamlit_webrtc import WebRtcMode, webrtc_streamer

    k = _keys(slug)
    kind = EXERCISES[slug]["kind"]
    was_playing = bool(st.session_state.get(k["coach_playing"]))
    live: LiveAnalysis | None = st.session_state.get(k["coach_live"])
    if live is None or (not was_playing and live.frames):
        live = LiveAnalysis(get_analyser(slug))       # fresh analyser for every camera session
        st.session_state[k["coach_live"]] = live
    draw = _overlay(kind)

    def on_frame(frame):  # runs in the WebRTC worker thread: no st.* calls here
        image = frame.to_ndarray(format="bgr24")
        return av.VideoFrame.from_ndarray(live.process(image, draw), format="bgr24")

    with video_col:
        ctx = webrtc_streamer(
            key=f"coach_{slug}",
            mode=WebRtcMode.SENDRECV,
            rtc_configuration=rtc_configuration(st.secrets),
            media_stream_constraints={"video": True, "audio": False},
            video_frame_callback=on_frame,
            async_processing=True,
        )
        ui.info_callout(LEAVE_WARNING, "warning")
    playing = bool(ctx.state.playing)

    if playing and not was_playing:
        live.meta["level"] = level                    # level locked at camera start
    if playing:
        with stats_panel:
            st.caption(f":material/lock: Level locked for this session: **{live.meta.get('level', level)}**")
            _live_metrics(slug, kind)
    elif was_playing:                                 # the camera was just stopped
        snap = live.snapshot()
        live.close()
        if snap["state"] is not None and snap["started_at"] is not None:
            st.session_state[k["coach_pending"]] = _make_pending(
                slug, live.meta.get("level", level), snap["state"], snap["started_at"],
                snap["last_frame_at"], source="camera")
        st.session_state[k["coach_playing"]] = False
        st.rerun()
    else:
        with stats_panel:
            _idle_panel(kind)
    st.session_state[k["coach_playing"]] = playing


# ---- uploaded video ---------------------------------------------------------
def _uploaded_video(user, slug: str, level: str) -> None:
    upload_col, tips_col = st.columns([2, 1], gap="large")
    with tips_col, st.container(border=True):
        st.markdown("#### :material/movie: Good clips")
        st.markdown("- Filmed from the side\n- Whole body in view\n- Good light, steady camera\n"
                    f"- MP4 or MOV, up to {MAX_UPLOAD_MB} MB")
    with upload_col:
        _upload_and_analyse(slug, level)


def _upload_and_analyse(slug: str, level: str) -> None:
    if show_unavailable(live=False, key="coach_upload"):
        return
    k = _keys(slug)
    kind = EXERCISES[slug]["kind"]
    upload = st.file_uploader(f"Upload a workout video (MP4 or MOV, max {MAX_UPLOAD_MB} MB)",
                              type=["mp4", "mov"], key=f"{slug}_coach_upload")
    if upload is None:
        return
    if upload.size > MAX_UPLOAD_MB * 1024 * 1024:
        ui.info_callout(f"This video is {upload.size / 1e6:.0f} MB. The limit is {MAX_UPLOAD_MB} MB.", "error")
        return
    if not st.button("Analyse video", type="primary", key=f"{slug}_coach_analyse", icon=":material/analytics:"):
        return

    analyser, detector = get_analyser(slug), None
    draw, preview, last_t, info = _overlay(kind), None, 0.0, None
    bar = st.progress(0.0, text="Analysing video…")
    try:
        detector = PoseDetector()
        suffix = ".mov" if upload.name.lower().endswith(".mov") else ".mp4"
        for t, frame, info in iter_video_frames(upload.getvalue(), suffix,
                                                progress=lambda p: bar.progress(p, text="Analysing video…")):
            pose = detector.detect(frame, int(t * 1000))
            state = analyser.update(pose, t)
            last_t = t
            if pose is not None:
                draw(frame, pose, state)
                preview = frame
    except Exception:
        log.exception("Video analysis failed")
        ui.info_callout("This video couldn't be analysed. Please try another MP4 or MOV file.", "error")
        return
    finally:
        if detector is not None:
            detector.close()
        bar.empty()

    state = analyser.state
    fps = info.fps if info else 30.0
    duration = max(last_t + 1.0 / fps, 0.0)
    ended = datetime.now(timezone.utc)
    started = ended - timedelta(seconds=duration)
    st.session_state[k["coach_pending"]] = _make_pending(slug, level, state, started, ended, source="video")
    if preview is not None:
        st.session_state[f"{slug}_coach_preview"] = preview
    st.rerun()


# ---- panel ------------------------------------------------------------------
def coach_panel(user, slug: str, level: str) -> None:
    """The Virtual Coach tab: a large video with a live stats panel beside it, or an
    uploaded video; then the save form."""
    st.caption(PRIVACY_NOTE)
    if _pending_result(user, slug):
        preview = st.session_state.get(f"{slug}_coach_preview")
        if preview is not None:
            st.image(preview, channels="BGR", caption="Last analysed frame", width=360)
        return
    st.session_state.pop(f"{slug}_coach_preview", None)
    last_save_badges(slug)

    source = st.segmented_control("Video source", list(SOURCES), format_func=SOURCES.get,
                                  default="camera", required=True, key=f"{slug}_coach_mode",
                                  label_visibility="collapsed")
    if source == "upload":
        _uploaded_video(user, slug, level)
    else:
        _live_camera(user, slug, level)
