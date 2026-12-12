"""The quiet `fr` worktree a gate devcontainer recorded (spec 2026-12-01-gate-blockers-shared
R13a).

Under quiet, a devcontainer acting for a feature mounts the `fr` worktree at its host path,
and its marker records that path as `artifact_checkout`. Inside the container `$HOME` is not
the host's, so the path `fr` would derive from it names nothing; `quiet_space` reads the
recorded path instead, only with container evidence, only once it is this repo's `fr`
worktree, and never creates anything there. A devcontainer acting for a feature with no
recorded path (one brought up before R13a) refuses inside the container. Under stealth a gate
workspace is never a devcontainer, so `stealth_space` never reads the key.

The marker sits in the workspace, which the container can write, so the recorded path is
never read on the host (no container evidence): there the derived path is always used, as
before R13a. Inside the container it is used only when the isolation state records the same
path. The state sits under the git common dir, which the container mounts read-write, so that
check catches a marker edited alone, not a container that rewrites both; the identity checks
bound what either can name.

The configuration worktree `fr-config` is mounted beside it (gh#2001), and nothing more is
recorded for it: it is the recorded `fr` worktree's sibling, as it is on the host.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from fr.settings import SettingsError

KEY = "artifact_checkout"


def _down(root: Path, marker: Mapping[str, Any]) -> str:
    branch = marker.get("branch") or "<branch>"
    return f"`fr isolation down --branch {branch}` removes it; then re-run the stage"


def recorded_checkout(root: Path, marker: Mapping[str, Any] | None, derived: Path) -> Path | None:
    """The quiet `fr` worktree to use instead of *derived* (the `$HOME`-derived path) for the
    workspace at *root*: None to use *derived*.

    Only with container evidence (`fr.isolation.where.container_evidence`, the check the
    external mode and the edit gate use) is the recorded path read: on the host it is always
    ignored, whatever it names and whether or not *derived* exists (review p5b-r1: a missing
    derived checkout is no sign of a container). Inside the container it is used when the
    marker and the isolation state both name it and it is an existing directory; a
    devcontainer acting for a feature with no recorded path refuses there (review p5b-r5:
    never on the host, hooks included). Never a fallback to either path."""
    from fr.isolation import where

    if not marker or marker.get("acts_for") is None or not where.container_evidence():
        return None
    raw = marker.get(KEY)
    if raw is None:
        if marker.get("target") == "devcontainer":
            raise SettingsError(
                f"{Path(root) / '.fr-isolation'}: this devcontainer acts for "
                f"{marker['acts_for']!r} but records no artifact checkout to read (it predates "
                f"R13a), so fr cannot reach the feature's artifacts from it; {_down(root, marker)}"
            )
        return None
    path = Path(str(raw))
    _same_as_state(root, marker, path)
    if not path.is_absolute() or not path.is_dir():
        raise SettingsError(
            f"{Path(root) / '.fr-isolation'}: the recorded artifact checkout {raw} is not a "
            f"directory here (is it mounted?); fr creates nothing there. {_down(root, marker)}"
        )
    return path


def recorded_config(root: Path) -> Path | None:
    """The `fr-config` worktree beside the recorded `fr` one for the workspace at *root*,
    inside a container that acts for a feature; None to use the `$HOME`-derived path. It may
    not exist: a container made before it was mounted has none (`missing_config`)."""
    from fr.isolation.marker import marker_at
    from fr.placement.quiet import CONFIG_BRANCH, worktree_path

    path = recorded_checkout(root, marker_at(Path(root)), worktree_path(root))
    if path is None:
        return None
    check_quiet(root, path)
    return path.parent / CONFIG_BRANCH


def missing_config(path: Path) -> SettingsError:
    """The refusal of a `fr-config` worktree this container does not mount: one created here
    would be registered in the repo's shared git dir at a path the host does not have."""
    return SettingsError(
        f"placement quiet: the configuration worktree {path} is not mounted in this container "
        "(it was made before fr mounted it); fr creates nothing there. `fr isolation rebuild "
        "--branch <this workspace's branch>` on the host mounts it"
    )


def _same_as_state(root: Path, marker: Mapping[str, Any], path: Path) -> None:
    """Refuse a recorded *path* the workspace's isolation state does not record too."""
    from fr.isolation.types import load_state

    branch = marker.get("branch")
    try:
        state = load_state(Path(root), str(branch)) if branch else None
    except (ValueError, OSError) as exc:  # l-errors-r3: said, never read as "records none"
        raise SettingsError(
            f"{Path(root) / '.fr-isolation'}: the isolation state of {branch} cannot be read "
            f"({exc}), so the recorded artifact checkout {path} cannot be checked against it; "
            f"fr uses neither. {_down(root, marker)}"
        ) from exc
    held = state.artifact_checkout if state is not None else None
    if held is None or Path(held).resolve() != path.resolve():
        raise SettingsError(
            f"{Path(root) / '.fr-isolation'}: the marker records the artifact checkout {path}, "
            f"but the isolation state records {held or 'none'}; fr uses neither. "
            f"{_down(root, marker)}"
        )


def _git(path: Path, *args: str) -> str | None:
    from fr.git import GitUnavailableError, git_answer

    try:
        done = git_answer(path, *args)
    except GitUnavailableError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def check_quiet(root: Path, path: Path) -> None:
    """Refuse a recorded *path* that is not this repo's `fr` worktree: a checkout whose git
    common dir is this workspace's, on branch `fr`."""
    from fr.placement.quiet import QUIET_BRANCH, head_branch

    mine = _git(Path(root), "rev-parse", "--path-format=absolute", "--git-common-dir")
    theirs = _git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    top = _git(path, "rev-parse", "--show-toplevel")
    same = (
        mine is not None
        and theirs is not None
        and Path(mine).resolve() == Path(theirs).resolve()
        and top is not None
        and Path(top).resolve() == path.resolve()
    )
    if not same or head_branch(path) != QUIET_BRANCH:
        raise SettingsError(
            f"placement quiet: the recorded artifact checkout {path} is not this repo's `fr` "
            f"worktree (another repo's checkout, a plain directory, or not on `{QUIET_BRANCH}`); "
            "fr will not read or write a feature there"
        )
