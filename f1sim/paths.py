"""Where the project keeps its data (git-ignored), and which code version produced an output."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path


def default_data_dir() -> Path:
    """`$F1SIM_DATA_DIR`, or `./data` in the current folder."""
    env = os.environ.get("F1SIM_DATA_DIR")
    return Path(env) if env else Path.cwd() / "data"


def code_version() -> tuple[str, bool | None]:
    """('git:<commit>', dirty?) for the folder the package lives in; ('unknown', None) without git."""
    root = Path(__file__).resolve().parent.parent
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=10)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return "unknown", None
    if commit.returncode != 0:
        return "unknown", None
    return f"git:{commit.stdout.strip()}", bool(status.stdout.strip())
