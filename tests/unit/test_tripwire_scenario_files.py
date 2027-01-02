"""No editor or `sed -i` backup is tracked under tests/scenarios/ (a macOS `sed -i` without a
suffix argument leaves `<file>-e`, which once shipped as a second copy of a scenario)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]
KNOWN_NON_SCRIPTS = {
    "_ci_step.py",
    "_fr_branch_says.py",
    "_omp_acp_walk.py",
    "_omp_upgrade_walk.py",
    "_opencode_shell.ts",
    "_queue_timeouts.py",
    "_sessions.py",
}


def _tracked(prefix: str) -> list[str]:
    done = subprocess.run(
        ["git", "ls-files", "-z", "--", prefix],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )  # fmt: skip
    return [p for p in done.stdout.split("\0") if p]


def test_every_top_level_file_of_the_scenarios_is_a_script_or_a_known_helper() -> None:
    top = [p for p in _tracked("tests/scenarios") if p.count("/") == 2]
    odd = [p for p in top if not p.endswith(".sh") and Path(p).name not in KNOWN_NON_SCRIPTS]
    assert not odd, f"not a scenario script or a known helper: {odd}"


def test_no_backup_suffix_is_tracked_anywhere() -> None:
    backups = [p for p in _tracked(".") if p.endswith(("-e", ".orig", ".bak", ".rej"))]
    assert not backups, backups
