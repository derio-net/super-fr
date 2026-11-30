"""docs/triage's authored-src keeps building as pinned issues close (gh#1005).

`pipeline.py` pins open issues on the pipeline diagram from a hand-written table, and
`build.py` runs it. Issues closing is the normal lifecycle, so a closed pin must drop off the
diagram visibly rather than abort the build, and a diagram that does fail is reported by
name. `build.py` writes no history fragments any more: the 2026-10-02 sections are the frozen
archive `history/archive/2026-10-02.html` (spec 2026-11-30-history-page-ux R11).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "docs" / "triage" / "derio-net--super-fr" / "authored-src"

OPEN_PINNED = 552  # pinned on "plan" in pipeline.py's table
CLOSED_PINNED = 985  # pinned on "judge + board"
UNPINNED = 99999


def _state(tmp_path: Path) -> Path:
    state = tmp_path / "state"
    shutil.copytree(SRC, state / "authored-src")
    (state / "architecture").mkdir(parents=True)
    return state


def _facts(state: Path) -> None:
    issues = [
        {"number": OPEN_PINNED, "title": "plan add-phase", "state": "open"},
        {"number": CLOSED_PINNED, "title": "partial in Done", "state": "closed"},
        {"number": UNPINNED, "title": "elsewhere", "state": "open"},
    ]
    (state / "facts.json").write_text(json.dumps({"issues": issues}))


def _run(
    state: Path, script: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(state / "authored-src" / script)],
        cwd="/",
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )


def test_a_closed_pin_drops_off_the_diagram_instead_of_aborting(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _facts(state)

    result = _run(state, "pipeline.py")

    assert result.returncode == 0, result.stderr
    page = (state / "architecture" / "pipeline.html").read_text()
    assert f'<tspan font-weight="600">#{OPEN_PINNED}</tspan>' in page
    assert f'<tspan font-weight="600">#{CLOSED_PINNED}</tspan>' not in page
    # dropped visibly: named on the page and on stderr, never silently
    assert f"#{CLOSED_PINNED}" in page.split("dropped", 1)[1]
    assert str(CLOSED_PINNED) in result.stderr
    assert f"issues/{UNPINNED}" in page


def test_a_failing_diagram_is_named_and_build_writes_no_history_fragment(tmp_path: Path) -> None:
    state = _state(tmp_path)  # no facts.json: pipeline.py cannot run
    bindir = tmp_path / "bin"
    bindir.mkdir()
    gh = bindir / "gh"
    gh.write_text("#!/bin/sh\necho '[]'\n")
    gh.chmod(0o755)
    env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}"}

    result = _run(state, "build.py", env)

    assert result.returncode != 0
    assert "pipeline.py" in result.stderr
    for name in ("closing-order.html", "origins-2026-10-02.html", "history-2026-10-02.html"):
        assert not (state / "history" / name).exists(), name  # R11: frozen in the archive
