"""Every run cursor a checkout holds: the one reader `fr gate` and `fr gate backfill` share."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fr.run.model import RunState


def all_cursors(root: Path) -> list[Path]:
    """Every run cursor this checkout holds, live then archived (archived runs count)."""
    from fr.artifacts.paths import artifact_root
    from fr.record.model import RUNS_REL
    from fr.run.model import IMPLEMENTED_RUNS_REL

    base = artifact_root(root)
    dirs = (base / RUNS_REL, base / IMPLEMENTED_RUNS_REL)
    return [p for d in dirs if d.is_dir() for p in sorted(d.glob("*.yaml"))]


class RunLookupError(Exception):
    """A named run this checkout does not hold, or cannot read."""


class RunNotFoundError(RunLookupError):
    """No cursor of the named run, live or archived: the one lookup failure another
    placement (`--stealth`) may answer."""


def find_run(root: Path, run: str) -> RunState:
    """Run *run*'s cursor, live or archived (archived runs count); `RunNotFoundError` when it is
    absent, `RunLookupError` naming why when it cannot be read. `fr gate pass`, `fr ops
    gate` and `fr tester gate` read it."""
    from fr.run.model import RunStateError, parse_run_state

    for path in all_cursors(root):
        if path.stem == run:
            try:
                return parse_run_state(path.read_text())
            except (RunStateError, OSError) as exc:
                raise RunLookupError(f"cannot read run {run!r} ({path}): {exc}") from exc
    raise RunNotFoundError(f"no run {run!r} in this checkout (live or archived)")
