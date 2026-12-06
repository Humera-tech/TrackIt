"""Angle maths and smoothing for pose analysis (pure Python + numpy).

Image coordinates: x to the right, y DOWN (pixels).
"""
from __future__ import annotations

import math
from collections import deque
from typing import Iterable

import numpy as np

from backend.pose.landmarks import Landmark, Pose
from config import POSE_VISIBILITY_MIN

VISIBILITY_THRESHOLD = POSE_VISIBILITY_MIN


def _vec(a: Landmark, b: Landmark) -> np.ndarray:
    return np.array([b.x - a.x, b.y - a.y], dtype=float)


def joint_angle(a: Landmark, b: Landmark, c: Landmark) -> float:
    """Angle ABC at b, in degrees (0–180). 180 = a, b, c in a straight line."""
    v1, v2 = _vec(b, a), _vec(b, c)
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 == 0 or n2 == 0:
        return 180.0
    cos = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
    return math.degrees(math.acos(cos))


def side_of_line(a: Landmark, c: Landmark, p: Landmark) -> float:
    """Where p is relative to the line a→c: > 0 below it (larger y on screen),
    < 0 above it, 0 on it. Independent of whether the person faces left or right."""
    if c.x == a.x:
        return 0.0
    line_y = a.y + (c.y - a.y) * (p.x - a.x) / (c.x - a.x)
    return p.y - line_y


def body_line_angle(shoulder: Landmark, hip: Landmark, ankle: Landmark) -> float:
    """Straightness of the body, 0–360 with 180 = perfectly straight.

    > 180: hips below the shoulder–ankle line (sagging);
    < 180: hips above it (piking / hips too high).
    """
    bend = 180.0 - joint_angle(shoulder, hip, ankle)
    return 180.0 + bend if side_of_line(shoulder, ankle, hip) > 0 else 180.0 - bend


def angle_to_vertical(a: Landmark, b: Landmark) -> float:
    """Angle (0–90) between the segment a–b and the vertical. 0 = upright."""
    dx, dy = abs(b.x - a.x), abs(b.y - a.y)
    if dx == 0 and dy == 0:
        return 0.0
    return math.degrees(math.atan2(dx, dy))


def angle_to_horizontal(a: Landmark, b: Landmark) -> float:
    """Angle (0–90) between the segment a–b and the horizontal. 0 = level."""
    return 90.0 - angle_to_vertical(a, b)


def distance(a: Landmark, b: Landmark) -> float:
    return math.hypot(b.x - a.x, b.y - a.y)


def midpoint(a: Landmark, b: Landmark) -> Landmark:
    return Landmark((a.x + b.x) / 2, (a.y + b.y) / 2, min(a.visibility, b.visibility))


def is_visible(lm: Landmark, threshold: float = VISIBILITY_THRESHOLD) -> bool:
    return lm.visibility >= threshold


def mean_visibility(pose: Pose, indexes: Iterable[int]) -> float:
    values = [pose[i].visibility for i in indexes]
    return sum(values) / len(values) if values else 0.0


class MovingAverage:
    """Simple moving average over the last `window` values."""

    def __init__(self, window: int = 5):
        self.window = max(1, window)
        self._values: deque[float] = deque(maxlen=self.window)

    def add(self, value: float) -> float:
        self._values.append(float(value))
        return self.value

    @property
    def value(self) -> float:
        return sum(self._values) / len(self._values) if self._values else 0.0

    def reset(self) -> None:
        self._values.clear()


class Debouncer:
    """Only changes its value after a new value has been seen `frames` times in a row,
    so one jittery frame can't flip a stage (and add a fake rep)."""

    def __init__(self, initial, frames: int = 3):
        self.value = initial
        self.frames = max(1, frames)
        self._candidate = initial
        self._streak = 0

    def update(self, candidate):
        if candidate is None or candidate == self.value:
            self._candidate, self._streak = self.value, 0
            return self.value
        if candidate == self._candidate:
            self._streak += 1
        else:
            self._candidate, self._streak = candidate, 1
        if self._streak >= self.frames:
            self.value, self._streak = candidate, 0
        return self.value

    def reset(self, value) -> None:
        self.value = self._candidate = value
        self._streak = 0
