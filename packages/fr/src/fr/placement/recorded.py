"""The artifact checkout a gate workspace recorded (spec 2026-12-01-gate-blockers-shared R13a).

A devcontainer acting for a feature mounts the quiet `fr` worktree, or the stealth tracking
clone, at its host path, and its marker records that path as `artifact_checkout`. Inside
the container `$HOME` is not the host's, so the path `fr` would derive from it names nothing;
`quiet_space` and `stealth_space` read the recorded path instead, only once it is that
placement's checkout for this repo, and never create anything there. A devcontainer acting
for a feature with no recorded path (one brought up before R13a) refuses.

The marker sits in the workspace, which the container can write, so the recorded path is
never taken on its word (security review of R13a): where the `$HOME`-derived checkout
exists (the host) it is always the one used, and a marker naming any other path refuses;
only where it does not exist (inside the container) is the recorded path used, and then
only when the isolation state records the same path. The state sits under the git common
dir, which the container mounts read-write, so that check catches a marker edited alone,
not a container that rewrites both; the identity checks bound what either can name.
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
    """The artifact checkout to use instead of *derived* (the `$HOME`-derived path) for the
    workspace at *root*: None to use *derived*. Where *derived* exists it is always used,
    and a marker naming another path refuses. Where it does not (inside the container), the
    recorded path when the marker and the isolation state both name it. Raises
    `SettingsError` for a devcontainer acting for a feature with no recorded path, a marker
    and a state that disagree, and a recorded path that is not an existing directory: never
    a fallback to either path."""
    if not marker or marker.get("acts_for") is None:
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
    if derived.exists():
        if path.resolve() != derived.resolve():
            raise SettingsError(
                f"{Path(root) / '.fr-isolation'}: the marker records the artifact checkout "
                f"{raw}, but on this host it is {derived}; fr uses neither. "
                f"{_down(root, marker)}"
            )
        return None
    _same_as_state(root, marker, path)
    if not path.is_absolute() or not path.is_dir():
        raise SettingsError(
            f"{Path(root) / '.fr-isolation'}: the recorded artifact checkout {raw} is not a "
            f"directory here (is it mounted?); fr creates nothing there. {_down(root, marker)}"
        )
    return path


def _same_as_state(root: Path, marker: Mapping[str, Any], path: Path) -> None:
    """Refuse a recorded *path* the workspace's isolation state does not record too."""
    from fr.isolation.types import load_state

    branch = marker.get("branch")
    try:
        state = load_state(Path(root), str(branch)) if branch else None
    except ValueError, OSError:
        state = None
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


def check_stealth(path: Path, ref: Any) -> None:
    """Refuse a recorded *path* that is not the tracking clone of *ref*: a clone whose
    origin is the tracking repo, on the tracking branch."""
    from fr.placement.stealth import _same_repo, origin_url

    url = origin_url(path) if (path / ".git").exists() else None
    head = _git(path, "symbolic-ref", "--quiet", "--short", "HEAD")
    if url is None or not _same_repo(url, ref.repo) or head != ref.branch:
        raise SettingsError(
            f"placement stealth: the recorded artifact checkout {path} is not the tracking "
            f"clone of {ref.text} (its origin is {url or 'unset'}, its branch "
            f"{head or 'detached'}); fr will not read or write a feature there"
        )
