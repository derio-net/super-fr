"""Where each harness keeps its sessions under the test's own `HOME`.

fr reads an operator's answer only from the harness's own store, never from one a
variable moves (`fr.run.telemetry.MovedStoreError`). The suite gives every test its
own `HOME` (`tests/conftest.py`), so a test that needs an answer lays the session out
at these places instead of setting `FR_TRANSCRIPT_ROOT`, `FR_OPENCODE_DB` or
`FR_OMP_SESSIONS_DIR`. A test that reads usage, dispatches or logs may still set them.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from fr.run.omp_store import SESSIONS_DIR
from fr.run.telemetry import CLAUDE_CODE_PROJECTS, OPENCODE_DB


def claude_projects() -> Path:
    """Claude Code's transcript root: `~/.claude/projects`."""
    return Path.home() / CLAUDE_CODE_PROJECTS


def opencode_db() -> Path:
    """OpenCode's database: `~/.local/share/opencode/opencode.db`."""
    return Path.home() / OPENCODE_DB


def omp_sessions() -> Path:
    """omp's sessions directory: `~/.omp/agent/sessions`."""
    return Path.home() / SESSIONS_DIR


def opencode_at_home(db: Path) -> Path:
    """A copy of `db` at OpenCode's own place; returns it."""
    home_db = opencode_db()
    home_db.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(db, home_db)
    return home_db
