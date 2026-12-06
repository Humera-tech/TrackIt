"""A small landmark type and the MediaPipe pose landmark indexes TrackIt uses.

Coordinates are in PIXELS (x right, y down), not MediaPipe's 0–1 values, so
angles are correct for non-square video. Use from_normalized() to convert.
No camera or MediaPipe imports here: pure Python.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Iterable, Sequence


@dataclass(frozen=True, slots=True)
class Landmark:
    x: float
    y: float
    visibility: float = 1.0


Pose = Sequence[Landmark]  # 33 landmarks in MediaPipe order


class P(IntEnum):
    """MediaPipe pose landmark indexes (subset)."""
    NOSE = 0
    LEFT_EAR = 7
    RIGHT_EAR = 8
    LEFT_SHOULDER = 11
    RIGHT_SHOULDER = 12
    LEFT_ELBOW = 13
    RIGHT_ELBOW = 14
    LEFT_WRIST = 15
    RIGHT_WRIST = 16
    LEFT_HIP = 23
    RIGHT_HIP = 24
    LEFT_KNEE = 25
    RIGHT_KNEE = 26
    LEFT_ANKLE = 27
    RIGHT_ANKLE = 28
    LEFT_HEEL = 29
    RIGHT_HEEL = 30
    LEFT_FOOT_INDEX = 31
    RIGHT_FOOT_INDEX = 32


# One side of the body, so analysers can work with whichever side faces the camera.
SIDES = {
    "left": {"ear": P.LEFT_EAR, "shoulder": P.LEFT_SHOULDER, "elbow": P.LEFT_ELBOW, "wrist": P.LEFT_WRIST,
             "hip": P.LEFT_HIP, "knee": P.LEFT_KNEE, "ankle": P.LEFT_ANKLE, "heel": P.LEFT_HEEL,
             "toe": P.LEFT_FOOT_INDEX},
    "right": {"ear": P.RIGHT_EAR, "shoulder": P.RIGHT_SHOULDER, "elbow": P.RIGHT_ELBOW, "wrist": P.RIGHT_WRIST,
              "hip": P.RIGHT_HIP, "knee": P.RIGHT_KNEE, "ankle": P.RIGHT_ANKLE, "heel": P.RIGHT_HEEL,
              "toe": P.RIGHT_FOOT_INDEX},
}

# Lines to draw for the skeleton overlay.
SKELETON = [
    (P.LEFT_SHOULDER, P.RIGHT_SHOULDER), (P.LEFT_HIP, P.RIGHT_HIP),
    (P.LEFT_SHOULDER, P.LEFT_HIP), (P.RIGHT_SHOULDER, P.RIGHT_HIP),
    (P.LEFT_SHOULDER, P.LEFT_ELBOW), (P.LEFT_ELBOW, P.LEFT_WRIST),
    (P.RIGHT_SHOULDER, P.RIGHT_ELBOW), (P.RIGHT_ELBOW, P.RIGHT_WRIST),
    (P.LEFT_HIP, P.LEFT_KNEE), (P.LEFT_KNEE, P.LEFT_ANKLE),
    (P.RIGHT_HIP, P.RIGHT_KNEE), (P.RIGHT_KNEE, P.RIGHT_ANKLE),
    (P.LEFT_ANKLE, P.LEFT_HEEL), (P.LEFT_HEEL, P.LEFT_FOOT_INDEX), (P.LEFT_ANKLE, P.LEFT_FOOT_INDEX),
    (P.RIGHT_ANKLE, P.RIGHT_HEEL), (P.RIGHT_HEEL, P.RIGHT_FOOT_INDEX), (P.RIGHT_ANKLE, P.RIGHT_FOOT_INDEX),
    (P.LEFT_EAR, P.LEFT_SHOULDER), (P.RIGHT_EAR, P.RIGHT_SHOULDER),
]


def from_normalized(points: Iterable, width: int, height: int) -> list[Landmark]:
    """Convert MediaPipe-style landmarks (attributes x, y in 0–1 and visibility)
    to pixel Landmarks. A missing visibility is treated as fully visible."""
    out = []
    for p in points:
        vis = getattr(p, "visibility", None)
        out.append(Landmark(float(p.x) * width, float(p.y) * height, 1.0 if vis is None else float(vis)))
    return out
