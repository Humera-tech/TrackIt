"""Desk posture analysis from a front-facing or side camera (pure Python).

Measures, compared with a calibrated "sitting straight" baseline:
- head_forward:      neck angle (shoulder→ear vs vertical) grew by > 12°
- shoulders_uneven:  shoulder line tilt changed by > 7°  (needs both shoulders)
- slouching:         vertical shoulder–hip distance shrank below 88% of baseline
                     (if hips are hidden by the desk: shoulder–nose distance instead)

Bad posture only counts once it has lasted BAD_AFTER_S (5 s): before that the
status is "warning" and the time still counts as good. Each bad episode adds
one alert and one event (issue + severity 1–3).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from backend.pose.geometry import (
    MovingAverage, angle_to_horizontal, angle_to_vertical, is_visible, midpoint,
)
from backend.pose.landmarks import P, Pose
from config import (
    POSE_MAX_FRAME_GAP_S, POSTURE_BAD_AFTER_S, POSTURE_CALIBRATION_FRAMES, POSTURE_DROP_RATIO,
    POSTURE_NECK_DELTA_DEG, POSTURE_SMOOTHING_FRAMES, POSTURE_TILT_DELTA_DEG,
)

ISSUES = ("slouching", "head_forward", "shoulders_uneven")
ISSUE_LABELS = {
    "slouching": "Slouching",
    "head_forward": "Head too far forward",
    "shoulders_uneven": "Shoulders uneven",
}
ISSUE_FEEDBACK = {
    "slouching": "Sit back and lengthen your spine",
    "head_forward": "Bring your head back over your shoulders",
    "shoulders_uneven": "Relax and level your shoulders",
}

# Thresholds live in config.py (see the comments there).
BAD_AFTER_S = POSTURE_BAD_AFTER_S
MAX_FRAME_GAP_S = POSE_MAX_FRAME_GAP_S
NECK_DELTA = POSTURE_NECK_DELTA_DEG      # degrees: issue / severity 2 / severity 3
TILT_DELTA = POSTURE_TILT_DELTA_DEG      # degrees
DROP_RATIO = POSTURE_DROP_RATIO          # current / baseline: issue / severity 2 / severity 3


@dataclass(frozen=True)
class Baseline:
    neck_angle: float | None
    shoulder_tilt: float | None
    drop: float | None
    drop_kind: str | None        # "torso" (shoulder–hip) or "head" (nose–shoulder)


@dataclass(frozen=True)
class PostureEventRecord:
    t: float                     # analyser time (same clock as update(t))
    issue: str
    severity: int                # 1–3


@dataclass(frozen=True)
class PostureState:
    status: str                  # uncalibrated / not_visible / good / warning / bad
    issue: str | None = None
    issue_label: str | None = None
    feedback: str | None = None
    severity: int = 0
    bad_for_seconds: float = 0.0
    good_seconds: float = 0.0
    tracked_seconds: float = 0.0
    score: float | None = None   # % of tracked time with good posture
    alerts: int = 0
    calibrated: bool = False


def _severity(value: float, thresholds: tuple[float, float, float], lower_is_worse: bool = False) -> int:
    first, second, third = thresholds
    if lower_is_worse:
        return 0 if value >= first else 1 if value >= second else 2 if value >= third else 3
    return 0 if value <= first else 1 if value <= second else 2 if value <= third else 3


class PostureAnalyser:
    def __init__(self, bad_after_s: float = BAD_AFTER_S, smoothing: int = POSTURE_SMOOTHING_FRAMES):
        self.bad_after_s = bad_after_s
        self.smoothing = smoothing
        self.baseline: Baseline | None = None
        self._recent: deque[dict] = deque(maxlen=POSTURE_CALIBRATION_FRAMES)   # raw measurements, for calibration
        self.reset_session()

    # -- measuring ------------------------------------------------------------
    @staticmethod
    def measure(pose: Pose | None) -> dict | None:
        """Raw posture measurements for one frame, or None if not enough is visible."""
        if pose is None or len(pose) < 33:
            return None
        ls, rs = pose[P.LEFT_SHOULDER], pose[P.RIGHT_SHOULDER]
        shoulders = [s for s in (ls, rs) if is_visible(s)]
        if not shoulders:
            return None

        neck = None
        sides = [(pose[P.LEFT_SHOULDER], pose[P.LEFT_EAR]), (pose[P.RIGHT_SHOULDER], pose[P.RIGHT_EAR])]
        visible = [(s, e) for s, e in sides if is_visible(s) and is_visible(e)]
        if visible:
            shoulder, ear = max(visible, key=lambda se: se[0].visibility + se[1].visibility)
            neck = angle_to_vertical(shoulder, ear)

        tilt = angle_to_horizontal(ls, rs) if len(shoulders) == 2 else None
        shoulder_mid = midpoint(ls, rs) if len(shoulders) == 2 else shoulders[0]

        lh, rh = pose[P.LEFT_HIP], pose[P.RIGHT_HIP]
        hips = [h for h in (lh, rh) if is_visible(h)]
        nose = pose[P.NOSE]
        if hips:
            hip = midpoint(lh, rh) if len(hips) == 2 else hips[0]
            drop, kind = hip.y - shoulder_mid.y, "torso"
        elif is_visible(nose):
            drop, kind = shoulder_mid.y - nose.y, "head"
        else:
            drop, kind = None, None

        if neck is None and drop is None:
            return None
        return {"neck": neck, "tilt": tilt, "drop": drop if drop and drop > 0 else None, "drop_kind": kind}

    # -- calibration ----------------------------------------------------------
    def calibrate(self, pose: Pose | None = None) -> bool:
        """Store the "sitting straight" baseline from the latest frames (and `pose`).
        Returns False if the person isn't visible enough."""
        current = self.measure(pose)
        if current is not None:
            self._recent.append(current)
        if not self._recent:
            return False

        def mean(key):
            values = [m[key] for m in self._recent if m[key] is not None]
            return sum(values) / len(values) if values else None

        kinds = [m["drop_kind"] for m in self._recent if m["drop_kind"]]
        kind = max(set(kinds), key=kinds.count) if kinds else None
        drops = [m["drop"] for m in self._recent if m["drop_kind"] == kind and m["drop"]]
        self.baseline = Baseline(
            neck_angle=mean("neck"), shoulder_tilt=mean("tilt"),
            drop=sum(drops) / len(drops) if drops else None, drop_kind=kind,
        )
        self._smooth = {k: MovingAverage(self.smoothing) for k in ("neck", "tilt", "drop")}
        self._bad_since = None
        return True

    @property
    def calibrated(self) -> bool:
        return self.baseline is not None

    # -- session --------------------------------------------------------------
    def reset_session(self) -> None:
        """Zero the counters (keeps the calibration)."""
        self.good_seconds = 0.0
        self.tracked_seconds = 0.0
        self.alerts = 0
        self.events: list[PostureEventRecord] = []
        self._last_t: float | None = None
        self._bad_since: float | None = None
        self._alerted_this_episode = False
        self._smooth = {k: MovingAverage(self.smoothing) for k in ("neck", "tilt", "drop")}
        self._state = PostureState(status="uncalibrated" if self.baseline is None else "good",
                                   calibrated=self.baseline is not None)

    @property
    def state(self) -> PostureState:
        return self._state

    def _worst_issue(self, m: dict) -> tuple[str | None, int]:
        b = self.baseline
        found: list[tuple[int, str]] = []
        if m["drop"] is not None and b.drop and m["drop_kind"] == b.drop_kind:
            ratio = self._smooth["drop"].add(m["drop"]) / b.drop
            found.append((_severity(ratio, DROP_RATIO, lower_is_worse=True), "slouching"))
        if m["neck"] is not None and b.neck_angle is not None:
            delta = self._smooth["neck"].add(m["neck"]) - b.neck_angle
            found.append((_severity(delta, NECK_DELTA), "head_forward"))
        if m["tilt"] is not None and b.shoulder_tilt is not None:
            delta = abs(self._smooth["tilt"].add(m["tilt"]) - b.shoulder_tilt)
            found.append((_severity(delta, TILT_DELTA), "shoulders_uneven"))
        found = [f for f in found if f[0] > 0]
        if not found:
            return None, 0
        # Highest severity wins; ties follow the order in ISSUES.
        severity, issue = max(found, key=lambda f: (f[0], -ISSUES.index(f[1])))
        return issue, severity

    def update(self, pose: Pose | None, t: float) -> PostureState:
        dt = 0.0 if self._last_t is None else min(max(t - self._last_t, 0.0), MAX_FRAME_GAP_S)
        self._last_t = t
        m = self.measure(pose)
        if m is not None:
            self._recent.append(m)

        if self.baseline is None:
            self._state = PostureState(status="uncalibrated", alerts=self.alerts)
            return self._state
        if m is None:
            self._bad_since = None
            self._alerted_this_episode = False
            self._state = PostureState(status="not_visible", good_seconds=self.good_seconds,
                                       tracked_seconds=self.tracked_seconds, score=self._score(),
                                       alerts=self.alerts, calibrated=True)
            return self._state

        issue, severity = self._worst_issue(m)
        self.tracked_seconds += dt
        if issue is None:
            self._bad_since = None
            self._alerted_this_episode = False
            self.good_seconds += dt
            status, bad_for = "good", 0.0
        else:
            if self._bad_since is None:
                self._bad_since = t
            bad_for = t - self._bad_since
            if bad_for < self.bad_after_s:
                status = "warning"
                self.good_seconds += dt  # short lapses don't count against you
            else:
                status = "bad"
                if not self._alerted_this_episode:
                    self._alerted_this_episode = True
                    self.alerts += 1
                    self.events.append(PostureEventRecord(t=t, issue=issue, severity=severity))

        self._state = PostureState(
            status=status, issue=issue, issue_label=ISSUE_LABELS.get(issue),
            feedback=ISSUE_FEEDBACK.get(issue, "Great posture!" if status == "good" else None),
            severity=severity, bad_for_seconds=round(bad_for, 1),
            good_seconds=round(self.good_seconds, 1), tracked_seconds=round(self.tracked_seconds, 1),
            score=self._score(), alerts=self.alerts, calibrated=True,
        )
        return self._state

    def _score(self) -> float | None:
        if self.tracked_seconds <= 0:
            return None
        return round(100.0 * min(self.good_seconds, self.tracked_seconds) / self.tracked_seconds, 1)
