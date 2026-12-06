"""Camera-side helpers: MediaPipe pose detection, drawing, availability checks,
WebRTC config and uploaded-video reading.

Heavy libraries (mediapipe, cv2, av, streamlit_webrtc) are imported lazily so
the rest of the app works when they're not installed. Nothing here is saved:
frames only live in memory while they're analysed.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import tempfile
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable, Iterator

import numpy as np

from backend.pose import SKELETON, Landmark, from_normalized
from config import (
    DEFAULT_ICE_SERVERS, POSE_DETECTION_CONFIDENCE, POSE_MODEL_PATH, VIDEO_ANALYSE_FPS,
    VIDEO_MAX_FRAME_WIDTH, VIDEO_MAX_UPLOAD_MB,
)


def _callout(text, kind):
    from frontend.ui import info_callout
    info_callout(text, kind)


log = logging.getLogger("trackit.pose")

MAX_UPLOAD_MB = VIDEO_MAX_UPLOAD_MB
ANALYSE_FPS = VIDEO_ANALYSE_FPS
MAX_FRAME_WIDTH = VIDEO_MAX_FRAME_WIDTH

# BGR colours
GREEN, ORANGE, RED, GREY, WHITE, BLACK = (80, 200, 80), (0, 165, 255), (60, 60, 230), (160, 160, 160), (255, 255, 255), (0, 0, 0)

_REQUIRED_MODULES = {
    "mediapipe": "mediapipe",
    "streamlit_webrtc": "streamlit-webrtc",
    "av": "av",
    "cv2": "opencv-contrib-python",
}


# ---- availability -----------------------------------------------------------
def missing_packages(live: bool = True) -> list[str]:
    """pip names of packages that aren't installed (live=False skips the camera ones)."""
    needed = _REQUIRED_MODULES if live else {k: v for k, v in _REQUIRED_MODULES.items()
                                             if k in ("mediapipe", "cv2")}
    return [pip for module, pip in needed.items() if importlib.util.find_spec(module) is None]


def unavailable_reason(live: bool = True) -> str | None:
    """A Markdown explanation of what's missing, or None if everything is ready."""
    missing = missing_packages(live)
    if missing:
        return ("The camera features need a few extra packages: **" + ", ".join(missing) + "**.  \n"
                "Install them with `pip install -r requirements.txt` (see the README), then restart the app.")
    if not POSE_MODEL_PATH.exists():
        return ("The pose model file is missing. Download it once with  \n"
                "`python scripts/download_models.py`  \nthen restart the app.")
    return None


def show_unavailable(live: bool, key: str) -> bool:
    """If the camera features can't run, explain why and return True. When only the model
    file is missing, offer to download it (works on hosts without a shell, e.g. Community Cloud)."""
    reason = unavailable_reason(live)
    if reason is None:
        return False
    import streamlit as st

    _callout(reason, "info")
    if not missing_packages(live) and not POSE_MODEL_PATH.exists():
        if st.button("Download the pose model (about 6 MB)", key=f"{key}_download_model",
                     icon=":material/download:", type="primary"):
            from backend.pose.model_file import ModelDownloadError, download_model
            with st.spinner("Downloading the pose model…"):
                try:
                    download_model()
                except ModelDownloadError:
                    log.exception("Pose model download failed")
                    _callout("The download failed. Please check the internet connection and try again.", "error")
                    return True
            st.rerun()
    return True


def rtc_configuration(secrets=None) -> dict:
    """ICE servers from secrets.toml ([webrtc] ice_servers) or Google's public STUN."""
    try:
        servers = secrets["webrtc"]["ice_servers"] if secrets is not None else None
    except Exception:  # no secrets file / no [webrtc] section
        servers = None
    if not servers:
        return {"iceServers": DEFAULT_ICE_SERVERS}
    # secrets entries are read-only mappings; the WebRTC component needs plain dicts/lists
    plain = [{k: (list(v) if isinstance(v, (list, tuple)) else v) for k, v in dict(s).items()} for s in servers]
    return {"iceServers": plain}


# ---- detection --------------------------------------------------------------
@lru_cache(maxsize=2)
def _model_bytes(path: str, mtime: float) -> bytes:
    """The pose model file, read from disk once per server process (mtime: reload if replaced).

    Landmarker instances can't be shared (each keeps its own video timestamps and isn't
    thread-safe), so only the model data is cached. functools.lru_cache rather than
    st.cache_resource because detectors are created in the WebRTC worker thread, which has
    no Streamlit script context."""
    with open(path, "rb") as fh:
        return fh.read()


class PoseDetector:
    """MediaPipe PoseLandmarker (Tasks API, VIDEO mode). Not thread-safe: use one
    per stream / per video. Timestamps passed to detect() must increase."""

    def __init__(self, model_path=POSE_MODEL_PATH):
        import mediapipe as mp  # lazy: optional dependency

        self._mp = mp
        model = _model_bytes(str(model_path), os.path.getmtime(model_path))
        options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=POSE_DETECTION_CONFIDENCE,
            min_pose_presence_confidence=POSE_DETECTION_CONFIDENCE,
            min_tracking_confidence=POSE_DETECTION_CONFIDENCE,
        )
        self._landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(options)
        self._last_ts = -1

    def detect(self, frame_bgr: np.ndarray, timestamp_ms: int | None = None) -> list[Landmark] | None:
        """Landmarks in pixel coordinates of `frame_bgr`, or None if nobody is found."""
        import cv2

        if timestamp_ms is None:
            timestamp_ms = int(time.monotonic() * 1000)
        timestamp_ms = max(int(timestamp_ms), self._last_ts + 1)  # MediaPipe requires increasing times
        self._last_ts = timestamp_ms
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        if not result.pose_landmarks:
            return None
        height, width = frame_bgr.shape[:2]
        return from_normalized(result.pose_landmarks[0], width, height)

    def close(self) -> None:
        try:
            self._landmarker.close()
        except Exception:  # pragma: no cover - best effort
            pass


def resize_for_detection(frame_bgr: np.ndarray) -> np.ndarray:
    import cv2

    height, width = frame_bgr.shape[:2]
    if width <= MAX_FRAME_WIDTH:
        return frame_bgr
    scale = MAX_FRAME_WIDTH / width
    return cv2.resize(frame_bgr, (MAX_FRAME_WIDTH, int(height * scale)), interpolation=cv2.INTER_AREA)


# ---- drawing ----------------------------------------------------------------
def draw_skeleton(frame: np.ndarray, pose: list[Landmark] | None, colour=GREEN, min_visibility: float = 0.5) -> None:
    import cv2

    if not pose:
        return
    for a, b in SKELETON:
        pa, pb = pose[a], pose[b]
        if pa.visibility >= min_visibility and pb.visibility >= min_visibility:
            cv2.line(frame, (int(pa.x), int(pa.y)), (int(pb.x), int(pb.y)), colour, 3, cv2.LINE_AA)
    for i in {i for pair in SKELETON for i in pair}:
        p = pose[i]
        if p.visibility >= min_visibility:
            cv2.circle(frame, (int(p.x), int(p.y)), 4, WHITE, -1, cv2.LINE_AA)


def draw_panel(frame: np.ndarray, lines: list[str], colour=GREEN) -> None:
    """Text lines in a dark box at the top-left; the first line is large."""
    import cv2

    if not lines:
        return
    scale = max(0.5, frame.shape[1] / 1100)
    y, sizes = 10, []
    for i, text in enumerate(lines):
        s = scale * (1.3 if i == 0 else 0.8)
        (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, s, 2)
        sizes.append((text, s, w, h))
    box_w = max(w for _, _, w, _ in sizes) + 20
    box_h = sum(h + 12 for *_, h in sizes) + 10
    overlay = frame.copy()
    cv2.rectangle(overlay, (5, 5), (5 + box_w, 5 + box_h), BLACK, -1)
    cv2.addWeighted(overlay, 0.55, frame, 0.45, 0, frame)
    for i, (text, s, _, h) in enumerate(sizes):
        y += h + 12
        cv2.putText(frame, text, (15, y), cv2.FONT_HERSHEY_SIMPLEX, s, colour if i == 0 else WHITE, 2, cv2.LINE_AA)


def draw_outline(frame: np.ndarray, colour, thickness: int = 10) -> None:
    import cv2

    height, width = frame.shape[:2]
    cv2.rectangle(frame, (0, 0), (width - 1, height - 1), colour, thickness)


# ---- shared live state ------------------------------------------------------
class LiveAnalysis:
    """Lock-protected bridge between the WebRTC worker thread (which feeds frames)
    and the Streamlit script (which reads snapshots). Lives in st.session_state.

    `analyser` is any object with update(pose, t) -> state. The detector is
    created lazily inside the worker thread on the first frame.
    """

    def __init__(self, analyser, model_path=POSE_MODEL_PATH):
        self._lock = threading.Lock()
        self.analyser = analyser
        self.model_path = model_path
        self.detector: PoseDetector | None = None
        self.started_at = None       # UTC datetime of the first analysed frame
        self.last_frame_at = None    # UTC datetime of the latest frame
        self.latest_pose: list[Landmark] | None = None
        self.state = None
        self.frames = 0
        self.error: str | None = None
        self.meta: dict = {}         # free-form (e.g. locked level), set by the page

    def process(self, frame_bgr: np.ndarray, draw: Callable[[np.ndarray, list | None, object], None]) -> np.ndarray:
        """Called from the worker thread for every frame. Returns the annotated frame."""
        from datetime import datetime, timezone

        frame = resize_for_detection(frame_bgr)
        try:
            if self.detector is None:
                self.detector = PoseDetector(self.model_path)
            pose = self.detector.detect(frame)
        except Exception as exc:  # keep the video running; show the problem on the page
            log.exception("Pose detection failed")
            with self._lock:
                self.error = str(exc)
            return frame
        now = datetime.now(timezone.utc)
        with self._lock:
            state = self.analyser.update(pose, time.time())
            self.state, self.latest_pose = state, pose
            self.started_at = self.started_at or now
            self.last_frame_at = now
            self.frames += 1
        draw(frame, pose, state)
        return frame

    def with_lock(self, fn):
        """Run fn(analyser) while holding the lock (e.g. posture calibration)."""
        with self._lock:
            return fn(self.analyser)

    def snapshot(self) -> dict:
        with self._lock:
            return {"state": self.state, "started_at": self.started_at, "last_frame_at": self.last_frame_at,
                    "frames": self.frames, "error": self.error, "has_pose": self.latest_pose is not None}

    def close(self) -> None:
        with self._lock:
            if self.detector is not None:
                self.detector.close()
                self.detector = None


# ---- uploaded videos --------------------------------------------------------
@dataclass(frozen=True)
class VideoInfo:
    fps: float
    frames: int
    duration_s: float


def iter_video_frames(data: bytes, suffix: str, progress: Callable[[float], None] | None = None
                      ) -> Iterator[tuple[float, np.ndarray, VideoInfo]]:
    """Yield (video_time_s, frame_bgr, info) for an uploaded file, sampled at ~ANALYSE_FPS.

    The bytes are written to a temporary file only because OpenCV needs a path;
    the file is deleted as soon as reading finishes (or fails).
    """
    import cv2

    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        capture = cv2.VideoCapture(path)
        if not capture.isOpened():
            raise ValueError("This video can't be opened. Please upload an MP4 or MOV file.")
        fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
        if fps <= 1 or fps > 240:
            fps = 30.0
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        info = VideoInfo(fps=fps, frames=total, duration_s=total / fps if total else 0.0)
        step = max(1, round(fps / ANALYSE_FPS))
        index = 0
        try:
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                if index % step == 0:
                    yield index / fps, resize_for_detection(frame), info
                    if progress and total:
                        progress(min(1.0, (index + 1) / total))
                index += 1
        finally:
            capture.release()
        if progress:
            progress(1.0)
    finally:
        try:
            os.remove(path)
        except OSError:  # pragma: no cover
            log.warning("Could not delete temporary video file %s", path)
