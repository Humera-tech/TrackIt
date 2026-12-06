"""Download the MediaPipe pose model used by the Virtual Coach and Posture Fixer.

Run from the project folder (with the virtual environment active):

    python scripts/download_models.py           # skip if already present
    python scripts/download_models.py --force   # download again

The file is saved to models/pose_landmarker_lite.task (git-ignored). The app can
also download it itself: the camera pages show a "Download the pose model" button.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # make the project importable

from backend.pose.model_file import ModelDownloadError, download_model  # noqa: E402
from config import POSE_MODEL_PATH, POSE_MODEL_URL  # noqa: E402


def _progress(done: int, total: int) -> None:
    if total:
        print(f"\r  {done / 1e6:5.1f} / {total / 1e6:.1f} MB", end="", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="download even if the file exists")
    force = parser.parse_args().force
    if POSE_MODEL_PATH.exists() and not force:
        print(f"Already present: {POSE_MODEL_PATH} ({POSE_MODEL_PATH.stat().st_size / 1e6:.1f} MB)")
        return
    print(f"Downloading {POSE_MODEL_URL}")
    try:
        path = download_model(force=force, progress=_progress)
    except ModelDownloadError as exc:
        raise SystemExit(f"\n{exc}") from None
    print(f"\nSaved {path}")


if __name__ == "__main__":
    main()
