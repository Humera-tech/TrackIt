"""Exercise analysers: turn a stream of poses into reps / hold time and form feedback.

Each analyser has update(pose, t) -> AnalyserState, where `pose` is a list of
pixel Landmarks (or None when no person was detected) and `t` is a time in
seconds (wall clock or video time; only differences matter).

Robustness rules shared by all analysers:
- Frames where the key joints aren't visible (visibility < POSE_VISIBILITY_MIN) are ignored and
  produce the feedback "Move so your whole body is in view".
- Angles are smoothed with a moving average, and stage changes are debounced:
  a new stage must be seen for POSE_DEBOUNCE_FRAMES frames in a row before it counts, so a jittery
  joint can't add a rep.
- form_score = % of tracked frames with good form (None until a frame is tracked).

All thresholds live in config.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend import catalog
from backend.pose.geometry import (
    Debouncer, MovingAverage, angle_to_horizontal, angle_to_vertical, body_line_angle, distance,
    is_visible, joint_angle, mean_visibility,
)
from backend.pose.landmarks import SIDES, Pose
from config import (
    BODY_LINE_MAX_DEG, BODY_LINE_MIN_DEG, LUNGE_DOWN_BELOW_DEG, LUNGE_KNEE_CHECK_BELOW_DEG,
    LUNGE_KNEE_PAST_TOES_RATIO, LUNGE_TORSO_MAX_LEAN_DEG, LUNGE_UP_ABOVE_DEG, PLANK_MAX_TILT_DEG,
    POSE_DEBOUNCE_FRAMES, POSE_MAX_FRAME_GAP_S, POSE_SIDE_SWITCH_MARGIN, POSE_SMOOTHING_FRAMES,
    PUSHUP_DOWN_BELOW_DEG, PUSHUP_UP_ABOVE_DEG,
)

NOT_VISIBLE = "Move so your whole body is in view"
MAX_FRAME_GAP_S = POSE_MAX_FRAME_GAP_S
BODY_LINE_MIN, BODY_LINE_MAX = BODY_LINE_MIN_DEG, BODY_LINE_MAX_DEG


@dataclass(frozen=True)
class AnalyserState:
    count: int = 0
    stage: str = "waiting"            # exercise-specific: "up"/"down", "holding"/"adjust", ...
    hold_seconds: float = 0.0
    good_form: bool = False
    feedback: tuple[str, ...] = ()
    form_score: float | None = None   # 0–100, None until a frame has been tracked
    tracking: bool = False            # key joints visible in the latest frame
    tracked_frames: int = 0
    angles: dict = field(default_factory=dict)  # latest smoothed angles (for display/debug)


class ExerciseAnalyser:
    """Base class. Subclasses set REQUIRED (joint names on one side) and _analyse()."""

    kind = "reps"
    REQUIRED: tuple[str, ...] = ()

    def __init__(self, debounce_frames: int = POSE_DEBOUNCE_FRAMES, smoothing: int = POSE_SMOOTHING_FRAMES):
        self.debounce_frames = debounce_frames
        self.smoothing = smoothing
        self.reset()

    # -- lifecycle ------------------------------------------------------------
    def reset(self) -> None:
        self.count = 0
        self.hold_seconds = 0.0
        self._tracked = 0
        self._good = 0
        self._last_t: float | None = None
        self._side: str | None = None
        self._smooth: dict[str, MovingAverage] = {}
        self.stage = Debouncer("waiting", self.debounce_frames)
        self._state = AnalyserState()

    @property
    def state(self) -> AnalyserState:
        return self._state

    def _avg(self, name: str, value: float) -> float:
        if name not in self._smooth:
            self._smooth[name] = MovingAverage(self.smoothing)
        return self._smooth[name].add(value)

    # -- helpers --------------------------------------------------------------
    def _pick_side(self, pose: Pose, joints: tuple[str, ...]) -> str:
        """The body side most visible to the camera; sticky unless the other is clearly better."""
        scores = {side: mean_visibility(pose, [SIDES[side][j] for j in joints]) for side in SIDES}
        best = max(scores, key=scores.get)
        if self._side is None or scores[best] - scores[self._side] > POSE_SIDE_SWITCH_MARGIN:
            if self._side is not None and best != self._side:
                for avg in self._smooth.values():  # angles from the other side aren't comparable
                    avg.reset()
            self._side = best
        return self._side

    def _joints(self, pose: Pose, side: str) -> dict:
        return {name: pose[idx] for name, idx in SIDES[side].items()}

    # -- main entry point -----------------------------------------------------
    def update(self, pose: Pose | None, t: float) -> AnalyserState:
        dt = 0.0 if self._last_t is None else min(max(t - self._last_t, 0.0), MAX_FRAME_GAP_S)
        self._last_t = t

        joints = None
        if pose is not None and len(pose) >= 33:
            side = self._pick_side(pose, self.REQUIRED)
            joints = self._joints(pose, side)
            if not all(is_visible(joints[j]) for j in self.REQUIRED):
                joints = None
        if joints is None:
            self._state = AnalyserState(
                count=self.count, stage=self.stage.value, hold_seconds=round(self.hold_seconds, 1),
                good_form=False, feedback=(NOT_VISIBLE,), form_score=self._score(),
                tracking=False, tracked_frames=self._tracked,
            )
            return self._state

        good, feedback, angles = self._analyse(pose, joints, dt)
        if good is not None:  # None = frame doesn't count towards form (e.g. not in position yet)
            self._tracked += 1
            self._good += int(good)
        self._state = AnalyserState(
            count=self.count, stage=self.stage.value, hold_seconds=round(self.hold_seconds, 1),
            good_form=bool(good), feedback=tuple(feedback), form_score=self._score(),
            tracking=True, tracked_frames=self._tracked, angles=angles,
        )
        return self._state

    def _score(self) -> float | None:
        return None if self._tracked == 0 else round(100.0 * self._good / self._tracked, 1)

    def _analyse(self, pose: Pose, j: dict, dt: float) -> tuple[bool | None, list[str], dict]:
        raise NotImplementedError

    def _count_transition(self, candidate: str | None, rep_from: str, rep_to: str) -> str:
        """Debounced stage update; a completed rep_from -> rep_to transition adds a rep."""
        previous = self.stage.value
        current = self.stage.update(candidate)
        if previous == rep_from and current == rep_to:
            self.count += 1
        return current


class PushUpAnalyser(ExerciseAnalyser):
    """Rep = elbow goes below 90° ("down") and back above 160° ("up").
    Form = body line shoulder–hip–ankle stays within 160–195°."""

    kind = "reps"
    REQUIRED = ("shoulder", "elbow", "wrist", "hip", "ankle")
    DOWN_BELOW, UP_ABOVE = PUSHUP_DOWN_BELOW_DEG, PUSHUP_UP_ABOVE_DEG

    def _analyse(self, pose, j, dt):
        elbow = self._avg("elbow", joint_angle(j["shoulder"], j["elbow"], j["wrist"]))
        line = self._avg("body_line", body_line_angle(j["shoulder"], j["hip"], j["ankle"]))

        candidate = "down" if elbow < self.DOWN_BELOW else "up" if elbow > self.UP_ABOVE else None
        stage = self._count_transition(candidate, "down", "up")

        good = BODY_LINE_MIN <= line <= BODY_LINE_MAX
        feedback = [] if good else ["Keep your hips in line"]
        if stage == "down":
            feedback.append("Push back up")
        elif stage == "up":
            feedback.append("Lower until your elbows reach 90°")
        return good, feedback, {"elbow": round(elbow), "body_line": round(line)}


class LungeAnalyser(ExerciseAnalyser):
    """Forward and reverse lunges. Rep = front knee below 100° ("down") and back
    above 160° ("up"). The front leg is the one whose knee is higher in the image
    (the back knee drops towards the floor). Form = torso within 20° of vertical,
    and the front knee not far past the toes."""

    kind = "reps"
    REQUIRED = ("hip", "knee", "ankle")   # shoulder: whichever side is visible (see _analyse)
    DOWN_BELOW, UP_ABOVE = LUNGE_DOWN_BELOW_DEG, LUNGE_UP_ABOVE_DEG
    TORSO_MAX_LEAN = LUNGE_TORSO_MAX_LEAN_DEG
    KNEE_PAST_TOES_RATIO = LUNGE_KNEE_PAST_TOES_RATIO  # of shin length
    KNEE_CHECK_BELOW = LUNGE_KNEE_CHECK_BELOW_DEG

    def _pick_side(self, pose, joints):
        legs = {s: pose[SIDES[s]["knee"]] for s in SIDES
                if all(is_visible(pose[SIDES[s][n]]) for n in ("hip", "knee", "ankle"))}
        if len(legs) == 2:
            front = min(legs, key=lambda s: legs[s].y)
            if front != self._side:
                self._smooth.pop("knee", None)
            self._side = front
            return front
        return super()._pick_side(pose, joints)

    def _analyse(self, pose, j, dt):
        knee = self._avg("knee", joint_angle(j["hip"], j["knee"], j["ankle"]))
        shoulder = max((pose[SIDES[s]["shoulder"]] for s in SIDES), key=lambda lm: lm.visibility)
        torso = (self._avg("torso", angle_to_vertical(j["hip"], shoulder))
                 if is_visible(shoulder) else 0.0)  # torso check skipped if no shoulder is visible

        candidate = "down" if knee < self.DOWN_BELOW else "up" if knee > self.UP_ABOVE else None
        stage = self._count_transition(candidate, "down", "up")

        feedback = []
        if torso > self.TORSO_MAX_LEAN:
            feedback.append("Keep your chest up")
        toe, heel = j["toe"], j["heel"]
        if is_visible(toe) and knee < self.KNEE_CHECK_BELOW:
            reference = heel if is_visible(heel) else j["ankle"]
            facing = 1.0 if toe.x >= reference.x else -1.0
            overshoot = (j["knee"].x - toe.x) * facing
            if overshoot > self.KNEE_PAST_TOES_RATIO * distance(j["knee"], j["ankle"]):
                feedback.append("Keep your front knee behind your toes")
        good = not feedback
        if stage == "down":
            feedback.append("Push back up")
        elif stage == "up":
            feedback.append("Step and lower your back knee")
        return good, feedback, {"knee": round(knee), "torso_lean": round(torso)}


class PlankAnalyser(ExerciseAnalyser):
    """Full and elbow plank. Hold time only grows while the body is horizontal
    (shoulder–ankle within 30° of level) AND the body line is 160–195°.
    Frames where you're not in plank position don't count towards form."""

    kind = "hold"
    REQUIRED = ("shoulder", "hip", "ankle")
    MAX_TILT = PLANK_MAX_TILT_DEG

    def _analyse(self, pose, j, dt):
        line = self._avg("body_line", body_line_angle(j["shoulder"], j["hip"], j["ankle"]))
        tilt = self._avg("tilt", angle_to_horizontal(j["shoulder"], j["ankle"]))
        horizontal = tilt <= self.MAX_TILT
        line_ok = BODY_LINE_MIN <= line <= BODY_LINE_MAX

        stage = self.stage.update("holding" if horizontal and line_ok else "adjust")
        if stage == "holding":
            self.hold_seconds += dt

        if not horizontal:
            return None, ["Get into plank position"], {"body_line": round(line), "tilt": round(tilt)}
        if line < BODY_LINE_MIN:
            feedback = ["Hips too high"]
        elif line > BODY_LINE_MAX:
            feedback = ["Hips sagging"]
        else:
            feedback = ["Great, hold it!"]
        return line_ok, feedback, {"body_line": round(line), "tilt": round(tilt)}


_REPS_ANALYSERS = {
    "push_ups": PushUpAnalyser,
    "forward_lunges": LungeAnalyser,
    "reverse_lunges": LungeAnalyser,
}


def get_analyser(exercise_slug: str) -> ExerciseAnalyser:
    """A fresh analyser for an exercise in backend/catalog.py.
    "hold" exercises get a PlankAnalyser; "reps" exercises their own analyser."""
    exercise = catalog.EXERCISES.get(exercise_slug)
    if exercise is None:
        raise KeyError(f"Unknown exercise {exercise_slug!r}")
    if exercise["kind"] == "hold":
        return PlankAnalyser()
    try:
        return _REPS_ANALYSERS[exercise_slug]()
    except KeyError:
        raise KeyError(f"No analyser for reps exercise {exercise_slug!r}") from None
