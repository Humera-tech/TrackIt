"""Project-wide paths and settings.

Paths are absolute, so the app works no matter which folder it is launched from.
"""
import os
import tomllib
from datetime import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
IMAGES_DIR = STATIC_DIR / "images"

# Database (SQLite). Override with the TRACKIT_DB_URL environment variable.
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "trackit.db"
DB_URL_ENV_VAR = "TRACKIT_DB_URL"

# Streamlit secrets files (read directly by the backend, which must not import streamlit).
# Same places Streamlit looks: the global file first, then the project file (wins).
SECRETS_PATH = BASE_DIR / ".streamlit" / "secrets.toml"
GLOBAL_SECRETS_PATH = Path.home() / ".streamlit" / "secrets.toml"
DEMO_USER_ENV_VAR = "TRACKIT_DEMO_USER"

# "Remember me" login: a random token in this cookie, its SHA-256 in auth_tokens.
AUTH_COOKIE_NAME = "trackit_auth"
REMEMBER_ME_DAYS = 30


_runtime_secrets: dict | None = None   # set by app.py from st.secrets (see use_secrets)


def _load_toml(path: Path) -> dict:
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh)
    except (FileNotFoundError, PermissionError, tomllib.TOMLDecodeError):
        return {}


def read_secrets() -> dict:
    """The app's secrets as a plain dict ({} if there are none). Lets non-Streamlit
    code (backend, scripts) read them: st.secrets if app.py passed them in, otherwise
    the secrets.toml files."""
    if _runtime_secrets is not None:
        return _runtime_secrets
    return {**_load_toml(GLOBAL_SECRETS_PATH), **_load_toml(SECRETS_PATH)}


def _support_email() -> str:
    # TODO: support@trackit.com is a placeholder until the real mailbox exists.
    return str(read_secrets().get("support_email") or "support@trackit.com").strip()


# Support address shown on Home, About, Community, Meetings and in the FAQs.
# Set `support_email = "..."` in secrets.toml to override.
SUPPORT_EMAIL = _support_email()


def use_secrets(values: dict | None) -> None:
    """Called by app.py with st.secrets (works on hosts that don't use a secrets.toml
    file, e.g. Streamlit Community Cloud). Call before importing the other modules."""
    global _runtime_secrets, SUPPORT_EMAIL
    if values:
        _runtime_secrets = dict(values)
        SUPPORT_EMAIL = _support_email()

# Virtual meetings: one coach, fixed 30-minute slots.
# Hours are in the coach's timezone; meetings are stored in coach time too.
COACH_TIMEZONE = "Asia/Kolkata"
MEETING_START = time(10, 0)      # first slot starts
MEETING_END = time(18, 0)        # last slot must end by this time
SLOT_MINUTES = 30
MAX_UPCOMING_PER_USER = 3
BOOK_DAYS_AHEAD = 30             # how far ahead (in coach days) a slot can be booked

# Pose detection (MediaPipe Tasks). The model file is downloaded by
# scripts/download_models.py and is not committed (models/ is git-ignored).
MODELS_DIR = BASE_DIR / "models"
POSE_MODEL_PATH = MODELS_DIR / "pose_landmarker_lite.task"
POSE_MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
                  "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task")

MODEL_DOWNLOAD_ENV_VAR = "TRACKIT_DOWNLOAD_MODEL"


def download_model_on_start() -> bool:
    """Download the pose model at startup if it's missing? (TRACKIT_DOWNLOAD_MODEL=1 or
    `download_model_on_start = true` in secrets. Off by default.)"""
    if os.environ.get(MODEL_DOWNLOAD_ENV_VAR, "").strip().lower() in ("1", "true", "yes"):
        return True
    return read_secrets().get("download_model_on_start") is True


# WebRTC: public STUN server used when secrets.toml has no [webrtc] ice_servers.
DEFAULT_ICE_SERVERS = [{"urls": ["stun:stun.l.google.com:19302"]}]

# ---- pose analysis thresholds (Virtual Coach) --------------------------------
# Angles are in degrees. Tune these if reps/holds are missed or over-counted.
POSE_DETECTION_CONFIDENCE = 0.5   # MediaPipe: min confidence to detect / keep tracking a person
POSE_VISIBILITY_MIN = 0.6         # a joint counts as visible at or above this MediaPipe visibility
POSE_DEBOUNCE_FRAMES = 3          # a new stage (up/down/holding) must be seen this many frames in a row
POSE_SMOOTHING_FRAMES = 5         # moving-average window for joint angles
POSE_SIDE_SWITCH_MARGIN = 0.15    # switch to the other body side only if it is this much more visible
POSE_MAX_FRAME_GAP_S = 0.5        # a longer gap between frames adds at most this much time
BODY_LINE_MIN_DEG = 160.0         # shoulder–hip–ankle line below this = hips too high (piking)
BODY_LINE_MAX_DEG = 195.0         # ... above this = hips sagging
PUSHUP_DOWN_BELOW_DEG = 90.0      # push-up "down" when the elbow angle is below this
PUSHUP_UP_ABOVE_DEG = 160.0       # push-up "up" (rep complete) when the elbow is above this
LUNGE_DOWN_BELOW_DEG = 100.0      # lunge "down" when the front knee angle is below this
LUNGE_UP_ABOVE_DEG = 160.0        # lunge "up" (rep complete) when the front knee is above this
LUNGE_TORSO_MAX_LEAN_DEG = 20.0   # torso lean from vertical above this = "Keep your chest up"
LUNGE_KNEE_CHECK_BELOW_DEG = 130.0  # only check knee-past-toes while the knee is bent below this
LUNGE_KNEE_PAST_TOES_RATIO = 0.3  # knee further past the toes than this × shin length = flagged
PLANK_MAX_TILT_DEG = 30.0         # shoulder–ankle line within this of horizontal = in plank position
COACH_MIN_RESULT_S = 3            # coach results shorter than this aren't offered for saving

# ---- posture thresholds (Posture Fixer) --------------------------------------
# Each tuple is (issue starts, severity 2, severity 3), compared with the calibrated baseline.
POSTURE_NECK_DELTA_DEG = (12.0, 20.0, 30.0)  # neck angle increase = head forward
POSTURE_TILT_DELTA_DEG = (7.0, 12.0, 18.0)   # shoulder tilt change = shoulders uneven
POSTURE_DROP_RATIO = (0.88, 0.80, 0.70)      # torso/head height vs baseline below this = slouching
POSTURE_BAD_AFTER_S = 5.0          # bad posture must last this long before it's "bad" (and alerts)
POSTURE_TOAST_EVERY_S = 30         # at most one bad-posture toast per this many seconds
POSTURE_SMOOTHING_FRAMES = 8       # moving-average window for posture measurements
POSTURE_CALIBRATION_FRAMES = 15    # Calibrate averages this many recent frames
POSTURE_UPLOAD_CALIBRATION_S = 3.0  # uploaded videos: the first seconds are the baseline

# ---- video input ------------------------------------------------------------
VIDEO_ANALYSE_FPS = 15            # uploaded videos are sampled at about this rate
VIDEO_MAX_FRAME_WIDTH = 640       # frames are scaled down to this width before detection
VIDEO_MAX_UPLOAD_MB = 50          # largest video upload accepted

# ---- coach chat -------------------------------------------------------------
CHAT_MAX_MESSAGE_CHARS = 1000     # longest message a user can send
CHAT_DAILY_LIMIT = 30             # user messages per user per local day
CHAT_HISTORY_MESSAGES = 20        # recent messages sent to the model as context
CHAT_TIMEOUT_S = 60               # provider request timeout
CHAT_MAX_OUTPUT_TOKENS = 600      # cap on reply length
