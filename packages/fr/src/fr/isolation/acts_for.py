"""`fr isolation up --acts-for <branch>` (spec 2026-12-01-gate-blockers-shared R13): a gate
stage's workspace whose artifact reads and writes resolve to another branch's feature.

`check` runs before `up` creates anything; `record` writes the key to the state and the
marker after it. The conditions themselves are `fr.placement.quiet.acts_for_problem`, which
`quiet_space` and `stealth_space` apply again at every later command.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fr.isolation.marker import MARKER
from fr.isolation.types import IsolationError, IsolationState, load_state, save_state


def _space_root(repo: Path, stealth: Any) -> tuple[str | None, Path]:
    """(placement, the artifact space's root) for a new workspace of *repo*."""
    from fr.artifacts import paths
    from fr.placement import quiet

    if stealth is not None:
        from fr.placement import stealth as st

        return paths.STEALTH, st.worktree_path(repo, stealth) / st.target_dir(repo)
    placement = paths.QUIET if quiet.read_switch(repo) is not None else None
    return placement, quiet.worktree_path(repo)


def check(repo: Path, branch: str, acts_for: str, stealth: Any) -> None:
    """Refuse, before anything is created, a workspace that may not act for *acts_for*, or
    one already recorded as acting for another branch."""
    from fr.placement.quiet import acts_for_problem
    from fr.settings import SettingsError

    try:
        prior = load_state(repo.resolve(), branch)
    except ValueError, OSError:
        prior = None
    if prior is not None and prior.acts_for not in (None, acts_for):
        raise IsolationError(
            f"the workspace {branch} acts for {prior.acts_for!r}, not {acts_for!r}; "
            f"`fr isolation down --branch {branch}` finishes it"
        )
    try:
        placement, root = _space_root(repo, stealth)
    except SettingsError as e:
        raise IsolationError(str(e)) from e
    problem = acts_for_problem(placement, branch, acts_for, root)
    if problem is not None:
        raise IsolationError(
            f"--acts-for {acts_for}: {problem}. A workspace acts for a feature only under "
            "placement quiet or stealth, on chore/ops-<slug> or chore/archive-<slug>, for the "
            "branch the feature's OWNER names (R13); nothing was created"
        )


def record(state: IsolationState, acts_for: str | None) -> IsolationState:
    """Write `acts_for` (given, else the one the state carried) to the state and the marker.
    A workspace that came up under repo placement records nothing and refuses."""
    acted = acts_for or state.acts_for
    if acted is None:
        return state
    if state.placement not in ("quiet", "stealth"):
        raise IsolationError(
            f"--acts-for {acted}: the workspace {state.branch} came up under placement "
            f"{state.placement or 'repo'}, not quiet or stealth; it acts for nothing"
        )
    if state.acts_for != acted:
        state = state.model_copy(update={"acts_for": acted})
        save_state(state)
    path = Path(state.worktree) / MARKER
    data = json.loads(path.read_text())
    if data.get("acts_for") != acted:
        path.write_text(json.dumps({**data, "acts_for": acted}, indent=2) + "\n")
    return state
