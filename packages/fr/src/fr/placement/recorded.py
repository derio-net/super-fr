"""The artifact checkout a gate workspace recorded (spec 2026-12-01-gate-blockers-shared R13a).

A devcontainer acting for a feature mounts the quiet `fr` worktree, or the stealth tracking
clone, at its host path, and its marker records that path as `artifact_checkout`. Inside
the container `$HOME` is not the host's, so the path `fr` would derive from it names nothing;
`quiet_space` and `stealth_space` read the recorded path instead, only once it is that
placement's checkout for this repo, and never create anything there. A devcontainer acting
for a feature with no recorded path (one brought up before R13a) refuses.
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


def recorded_checkout(root: Path, marker: Mapping[str, Any] | None) -> Path | None:
    """The artifact checkout the marker at *root* records, or None when it records none and
    the workspace is no devcontainer (a host worktree derives the path as before). Raises
    `SettingsError` for a devcontainer acting for a feature with none, and for a recorded
    path that is not an existing directory: never a fallback to the `$HOME` path."""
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
    if not path.is_absolute() or not path.is_dir():
        raise SettingsError(
            f"{Path(root) / '.fr-isolation'}: the recorded artifact checkout {raw} is not a "
            f"directory here (is it mounted?); fr creates nothing there. {_down(root, marker)}"
        )
    return path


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
