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
    from fr.placement.unconverted import reader_layout

    problem = acts_for_problem(
        placement, branch, acts_for, lambda: reader_layout(repo, placement or "", root)
    )
    if problem is not None:
        raise IsolationError(
            f"--acts-for {acts_for}: {problem}. A workspace acts for a feature only under "
            "placement quiet or stealth, on chore/ops-<slug> or chore/archive-<slug>, for the "
            "branch the feature's `feature.yaml` names (R13); nothing was created"
        )


def artifact_checkout_path(repo: Path) -> Path:
    """The quiet `fr` worktree a devcontainer acting for a feature mounts at its host path
    (spec 2026-12-01-gate-blockers-shared R13a; under stealth `up` refuses first), created on
    the host when absent. Absolute."""
    from fr.placement import quiet
    from fr.settings import SettingsError

    try:
        return quiet.ensure_worktree(repo).resolve()
    except SettingsError as e:
        raise IsolationError(str(e)) from e


def mount_source(repo: Path, state: Any) -> Path | None:
    """The artifact checkout `devcontainer up` mounts for *state* (R13a, lens
    l-security-r2): never the value the isolation state records, which the container can
    write, but the quiet `fr` worktree recomputed on the host, and only for a workspace that
    acts for a feature. A recorded value that differs from it, or a path holding a comma
    (it would add mount options), refuses."""
    if state.acts_for is None:
        return None
    path = artifact_checkout_path(repo)
    recorded = state.artifact_checkout
    if recorded is not None and Path(recorded).resolve() != path:
        raise IsolationError(
            f"the isolation state of {state.branch} records the artifact checkout {recorded}, "
            f"but this repo's `fr` worktree is {path}; fr mounts neither. "
            f"`fr isolation down --branch {state.branch}` removes the workspace"
        )
    if "," in str(path):
        raise IsolationError(
            f"the `fr` worktree path {path} holds a comma, which a bind mount cannot carry; "
            "nothing was mounted"
        )
    return path


def mount_args(repo: Path, artifact_checkout: Path | None) -> list[str]:
    """The `devcontainer up` arguments that mount a gate workspace's placement worktrees at
    their host paths: the artifact checkout (R13a) and, beside it, the configuration
    worktree `fr-config` when the repo has one (gh#2001). None for any other workspace.

    Both are read-write: the devcontainer CLI's `--mount` takes no read-only option. The
    container already holds the repo's git dir read-write, the configuration branch's
    remote-tracking ref included, so this gives it nothing it could not change before."""
    from fr.placement import quiet
    from fr.settings import SettingsError

    if artifact_checkout is None:
        return []
    try:
        config = quiet.ensure_config_worktree(repo)
    except SettingsError as e:
        raise IsolationError(str(e)) from e
    mounted = [artifact_checkout, *([config.resolve()] if config is not None else [])]
    return [f"--mount=type=bind,source={p},target={p}" for p in mounted]
