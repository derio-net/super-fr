"""`fr isolation up --acts-for <branch>` (spec 2026-12-01-gate-blockers-shared R13): a gate
stage's workspace whose artifact reads and writes resolve to another branch's feature.

`check` runs before `up` creates anything; each target's `up` then writes the key with the
state and the marker (`carried_state`), so no marker ever exists without it. The conditions
themselves are `fr.placement.quiet.acts_for_problem`, which `quiet_space` and `stealth_space`
apply again at every later command.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fr.isolation.types import IsolationError, load_state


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


def artifact_checkout_path(repo: Path, placement: str | None, stealth: Any) -> Path:
    """The artifact checkout a devcontainer acting for a feature mounts at its host path
    (spec 2026-12-01-gate-blockers-shared R13a): the quiet `fr` worktree (created on the host
    when absent), or the stealth tracking clone, which must already be there. Absolute."""
    from fr.artifacts import paths
    from fr.placement import quiet
    from fr.settings import SettingsError

    try:
        if placement == paths.STEALTH and stealth is not None:
            from fr.placement import stealth as st

            path = st.worktree_path(repo, stealth)
            if not (path / ".git").exists():
                raise IsolationError(
                    f"the stealth tracking clone {path} is not there, so it cannot be mounted; "
                    "nothing was created"
                )
            return path.resolve()
        return quiet.ensure_worktree(repo).resolve()
    except SettingsError as e:
        raise IsolationError(str(e)) from e
