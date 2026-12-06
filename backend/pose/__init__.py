"""Pose analysis (pure Python + numpy): no Streamlit, no camera, no MediaPipe.

The frontend turns camera/video frames into Landmarks (see landmarks.from_normalized)
and feeds them to an analyser.
"""
from backend.pose.exercises import (
    AnalyserState, ExerciseAnalyser, LungeAnalyser, PlankAnalyser, PushUpAnalyser, get_analyser,
)
from backend.pose.landmarks import SKELETON, Landmark, P, from_normalized
from backend.pose.posture import (
    ISSUE_FEEDBACK, ISSUE_LABELS, ISSUES, PostureAnalyser, PostureEventRecord, PostureState,
)

__all__ = [
    "AnalyserState", "ExerciseAnalyser", "LungeAnalyser", "PlankAnalyser", "PushUpAnalyser", "get_analyser",
    "SKELETON", "Landmark", "P", "from_normalized",
    "ISSUE_FEEDBACK", "ISSUE_LABELS", "ISSUES", "PostureAnalyser", "PostureEventRecord", "PostureState",
]
