"""Download the MediaPipe pose model (used by scripts/download_models.py and by the
"Download the pose model" button in the app). No Streamlit here."""
from __future__ import annotations

import tempfile
import urllib.request
from pathlib import Path
from typing import Callable

from config import POSE_MODEL_PATH, POSE_MODEL_URL

MIN_EXPECTED_BYTES = 1_000_000  # the lite model is ~5–6 MB; anything tiny is an error page


class ModelDownloadError(RuntimeError):
    pass


def download_model(force: bool = False, progress: Callable[[int, int], None] | None = None) -> Path:
    """Download the model to POSE_MODEL_PATH (skipped if present, unless `force`).
    `progress(done_bytes, total_bytes)` is called while downloading (total may be 0)."""
    if POSE_MODEL_PATH.exists() and not force:
        return POSE_MODEL_PATH
    POSE_MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Download to a temp file first so an interrupted download never leaves a broken model.
    with tempfile.NamedTemporaryFile(dir=POSE_MODEL_PATH.parent, suffix=".part", delete=False) as tmp:
        tmp_path = Path(tmp.name)
        try:
            with urllib.request.urlopen(POSE_MODEL_URL, timeout=60) as response:
                total = int(response.headers.get("Content-Length") or 0)
                done = 0
                while chunk := response.read(256 * 1024):
                    tmp.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
        except OSError as exc:
            tmp.close()
            tmp_path.unlink(missing_ok=True)
            raise ModelDownloadError(f"Download failed: {exc}") from exc
    if tmp_path.stat().st_size < MIN_EXPECTED_BYTES:
        tmp_path.unlink(missing_ok=True)
        raise ModelDownloadError("The download looks incomplete (file too small). Please try again.")
    tmp_path.replace(POSE_MODEL_PATH)
    return POSE_MODEL_PATH
