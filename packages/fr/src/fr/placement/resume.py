"""Whether a command line is the one that finishes a move that stopped (spec
2026-12-12-fr-branch-layout R23, #1986).

A move keeps its progress in a state file in the repository's git directory, from its first
step to its last. Between two steps the repository may be one that every reader refuses, and
must: `origin/fr` holds the artifacts while nothing says quiet yet. The one command that may
still run there is the one that stopped, so the gate (`fr.artifacts.trigger`) asks here. The
answer is yes only for `fr placement move` with the destination, the tracking ref and the run
the state file names; a state file that cannot be read says nothing.

A conversion needs no such answer: it keeps no state file, because it writes objects only
until its one push, and after that push the branch is converted.
"""

from __future__ import annotations

import json
import shlex
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from fr.artifacts import paths

STATE_NAME: Final = "fr-placement-move.json"
"""The move's progress, in the repository's common git directory (R25: never in the tree)."""

ASKED: Final = ("to", "tracking", "run")
"""What makes one move, in the state file and on the command line."""


def same_move(state: Mapping[str, Any], to: str, tracking: str | None, run: str | None) -> bool:
    """Whether these options name the move *state* is of. A run's move takes its tracking ref
    from its workspace, so one that is not given there is the recorded one."""
    if run is not None and tracking is None:
        tracking = state.get("tracking")
    return (state.get("to"), state.get("tracking"), state.get("run")) == (to, tracking, run)


def read_state(path: Path) -> dict[str, Any] | None:
    """The state file at *path*; None when it is not one this fr can read."""
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(state, dict) or not isinstance(state.get("done"), list):
        return None
    return (
        state
        if state.get("to") in (paths.REPO, paths.QUIET, paths.STEALTH) and "from" in state
        else None
    )


def command(state: Mapping[str, Any]) -> str:
    """The command that finishes the move *state* is of, with every option that makes it that
    move; no command to copy when one of them is not printable."""
    words = ["fr", "placement", "move"]
    for option in ASKED:
        value = state.get(option)
        if option == "tracking" and state.get("run") is not None:
            continue  # the workspace of the run names it
        if value is not None:
            words += [f"--{option}", str(value)]
    if not all(word.isprintable() for word in words):
        return "the command it was started with"
    return f"`{shlex.join(words)}`"


def _options(tokens: Sequence[str]) -> dict[str, str] | None:
    """The options of `placement move`, as the CLI reads them; None for another command or a
    line that names one twice or without its value."""
    words = list(tokens)
    if words[:2] != ["placement", "move"]:
        return None
    given: dict[str, str] = {}
    rest = iter(words[2:])
    for word in rest:
        name, eq, value = word.partition("=")
        if not name.startswith("--"):
            return None
        value = value if eq else next(rest, "")
        if not value or name in given:
            return None
        given[name] = value
    return given


def finishes_the_move(root: Path, tokens: Sequence[str]) -> bool:
    """Whether the command line *tokens* (after `fr`) finishes the move whose state file is in
    the repository at *root*."""
    given = _options(tokens)
    if given is None or "--to" not in given:
        return False
    common = paths._common_dir(Path(root))
    if common is None:
        return False
    state = read_state(common / STATE_NAME)
    return state is not None and same_move(
        state, given["--to"], given.get("--tracking"), given.get("--run")
    )
