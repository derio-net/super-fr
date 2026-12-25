"""Whether a command line is the one that finishes a move that stopped (spec
2026-12-12-fr-branch-layout R23, #1986).

A move keeps its progress in a state file in the repository's git directory, from its first
step to its last. Between two steps the repository may be one that every reader refuses, and
must: `origin/fr` holds the artifacts while nothing says quiet yet. The one command that may
still run there is the one that stopped, so the gate (`fr.artifacts.trigger`) asks here. The
answer is yes only for `fr placement move` with the destination, the tracking ref and the run
the state file names, and for a run only in the workspace it names; a state file that cannot be
read says nothing.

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
from fr.placement import forms

STATE_NAME: Final = "fr-placement-move.json"
"""The move's progress, in the repository's common git directory (R25: never in the tree)."""

ASKED: Final = ("to", "tracking", "run")
"""What makes one move, in the state file and on the command line."""


def same_move(state: Mapping[str, Any], to: str, tracking: str | None, run: str | None) -> bool:
    """Whether these options name the move *state* is of. A run's move takes its tracking ref
    from its workspace, so one that is not given there is the recorded one. A ref is compared
    without its credentials: a message shows none, and the move goes on with the recorded one."""
    recorded = state.get("tracking")
    if run is not None and tracking is None:
        tracking = recorded
    return (state.get("to"), _shown(recorded), state.get("run")) == (to, _shown(tracking), run)


def _shown(tracking: object) -> str | None:
    """A tracking ref for a message or for `same_move`, never with a credential."""
    from fr.placement.stealth import shown_ref

    return None if tracking is None else shown_ref(str(tracking))


def _toplevel(root: Path) -> Path:
    here = Path(root).resolve()
    return next((at for at in (here, *here.parents) if (at / ".git").exists()), here)


def workspace(root: Path) -> str:
    """The checkout at *root*, as the state of a run's move names the one it was started in: the
    state file is every checkout's of the clone, and the run is this one's."""
    return str(_toplevel(root))


def _up(root: Path, state: Mapping[str, Any]) -> str:
    """The command that makes the workspace of a run's move again, under the placement that the
    move had given it when it went: fr keeps that, and takes no other one."""
    from fr.isolation.types import load_state
    from fr.placement.stealth import command_ref

    branch = str(state.get("branch") or "")
    try:
        kept = load_state(_toplevel(root), branch) if branch else None
    except OSError, ValueError:
        return f"`fr isolation up` for its branch, {forms.plain(branch)}"
    moved = kept.placement != paths.STEALTH if kept is not None else "switch" in state["done"]
    argv = ["fr", "isolation", "up"]
    if not moved:
        argv += ["--stealth", command_ref(str(state.get("tracking")))]
    argv += ["--branch", branch]
    if not branch or not all(part.isprintable() for part in argv):
        return "`fr isolation up` for its branch"
    return f"`{shlex.join(argv)}`"


def elsewhere(state: Mapping[str, Any], root: Path) -> str | None:
    """Why the checkout at *root* cannot finish the move that *state* is of, with what to do;
    None when it can. Only a run's move belongs to one checkout: it writes that one's placement
    and, at its end, takes that one's run off the tracking repository."""
    if state.get("run") is None:
        return None
    where, again = state.get("workspace"), command(state)
    if isinstance(where, str) and where:
        if where == workspace(root):
            return None
        if Path(where).is_dir():
            return f"it was started in the workspace {forms.plain(where)}: run {again} there"
        return (
            f"the workspace it was started in, {forms.plain(where)}, is gone, and no other one "
            f"has that run: make it again with {_up(root, state)}, then run {again} there"
        )
    from fr.isolation.marker import marker_at

    marker = marker_at(_toplevel(root)) or {}
    tracking = marker.get("tracking")
    ref = tracking.get("ref") if isinstance(tracking, dict) else None
    if marker.get("placement") == paths.STEALTH and ref == state.get("tracking"):
        return None
    named = forms.plain(str(_shown(state.get("tracking"))))
    return (
        "its state file does not say in which workspace it was started (an older fr began it), and "
        f"this is no stealth workspace of {named}: run {again} "
        "in the workspace of that run. Where that one is under another placement already, name it "
        'in the state file first: `"workspace": "<its directory>"`'
    )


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
            words += [f"--{option}", str(_shown(value) if option == "tracking" else value)]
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
    return (
        state is not None
        and same_move(state, given["--to"], given.get("--tracking"), given.get("--run"))
        and elsewhere(state, Path(root)) is None
    )
