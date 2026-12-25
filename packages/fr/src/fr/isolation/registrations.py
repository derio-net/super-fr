"""Git's registrations of worktrees whose folder is gone, cleared one at a time.

`git worktree add` refuses a path that is "missing but already registered", and a branch that
any registration holds, its folder there or not. Never a global `git worktree prune` (review
pr1431-n1): in a devcontainer the host's other worktrees are not mounted, so a prune would
deregister every one of them. A locked entry is left alone, as prune leaves it.

An entry is deleted only for the worktree that replaces it at the same path; one elsewhere is
detached. Its folder may still be somewhere (a container's home, a disk not mounted), and the
folder's `.git` file names the entry: deleted, git would give the same name to a new worktree,
and two working trees would share one index, each undoing the other's commits (review d-r1)."""

from __future__ import annotations

import contextlib
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple


class _Freed(NamedTuple):
    entry: Path
    held: Path
    sha: str


def forget_stale_entry(root: Path, path: Path) -> None:
    """Clear the registration of the worktree at *path* when it is gone, and no other: for a
    path only fr uses. In a container a relative record is left alone: read from the mounted
    clone it can name the container's own path, while the entry is still the host's live
    worktree (review d-r12)."""
    from fr.isolation import where

    for entry, record in _entries(root):
        if not _is_leftover_of(entry, record, path):
            continue
        if record.is_absolute() or not where.container_evidence():
            shutil.rmtree(entry, ignore_errors=True)


def release_absent_holder(
    root: Path, path: Path, branch: str, *, because: str, ours: Callable[[Path], bool]
) -> None:
    """Free *branch*, wanted at *path*, from a registration whose folder this host does not
    have and that *ours* accepts, by detaching the entry at its commit. Said on stderr."""
    _say(_detach_holders(root, branch, ours), path, branch, because)


@contextlib.contextmanager
def taking_over(root: Path, path: Path, branch: str) -> Iterator[None]:
    """Around the `git worktree add` of *branch* at *path* (gh#2237): *branch*'s own leftover
    at *path* is out of the way, and one elsewhere is detached, which is said. When the body
    raises and made no worktree, both are put back, so a disk that was only unmounted finds
    its registration again.

    Nothing is done in a container: there a missing path may be the host's live worktree
    (review pr1431-n1), at the very same path when the two share a home."""
    from fr.isolation import where

    if where.container_evidence():
        yield
        return
    aside = _set_aside(root, path, branch)
    freed = _detach_holders(root, branch, lambda held: True)
    try:
        yield
    except BaseException:
        if _not_here(path / ".git"):
            for entry, kept in aside:
                with contextlib.suppress(OSError):  # one that cannot go back is kept there
                    kept.rename(entry)
                    kept.parent.rmdir()
            for one in freed:
                _git(root, one.entry, "symbolic-ref", "HEAD", _ref(branch))
        raise
    for _, kept in aside:
        shutil.rmtree(kept.parent, ignore_errors=True)
    _say(freed, path, branch, "its folder is gone")


def leftover_advice(root: Path, path: Path, branch: str) -> str:
    """What to run when a registration fr will not clear itself is in the way: the one of a
    missing folder at *path*, or of one that holds *branch*. Empty when there is none."""
    lines = []
    for entry, record in _entries(root):
        held = (entry / record).parent
        at_path = (held / ".git").resolve() == (path / ".git").resolve()
        if not _not_here(held) or not (at_path or _holds(root, entry, branch)):
            continue
        force = "--force --force" if _locked(entry) else "--force"
        lines.append(
            f"\ngit still registers a worktree at {held}, which is not here. If that folder is "
            "gone for good (not on a disk that is not mounted, nor on another host that shares "
            f"this clone), clear that registration alone: `git -C {shlex.quote(str(root))} "
            f"worktree remove {force} {shlex.quote(str(held.resolve()))}`"
        )
    return "".join(lines)


def _set_aside(root: Path, path: Path, branch: str) -> list[tuple[Path, Path]]:
    """Move *branch*'s stale entry at *path* out of git's sight: (its place, where it is)."""
    moved = []
    for entry, record in _entries(root):
        if _is_leftover_of(entry, record, path) and _holds(root, entry, branch):
            try:
                kept = Path(tempfile.mkdtemp(prefix="fr-leftover-", dir=entry.parent.parent))
                moved.append((entry, entry.rename(kept / entry.name)))
            except OSError:
                continue  # git then refuses, naming the path
    return moved


def _detach_holders(root: Path, branch: str, ours: Callable[[Path], bool]) -> list[_Freed]:
    """Detach, at its commit, each entry that has *branch* checked out in a folder this host
    does not have. One in the middle of a rebase is left: its state is work, and `HEAD` alone
    does not free the branch. Never inside a container (review pr1431-n1)."""
    from fr.isolation import where

    freed: list[_Freed] = []
    if where.container_evidence():
        return freed
    for entry, record in _entries(root):
        # a relative record (`worktree.useRelativePaths`) is relative to the entry (d-r9)
        held = (entry / record).parent
        if not ours(held) or not _not_here(held) or _locked(entry):
            continue
        sha = _git(root, entry, "rev-parse", "--verify", "--quiet", "HEAD")
        if not sha or _git(root, entry, "symbolic-ref", "--quiet", "HEAD") != _ref(branch):
            continue
        if _git(root, entry, "update-ref", "--no-deref", "HEAD", sha) is not None:
            freed.append(_Freed(entry, held, sha))
    return freed


def _say(freed: list[_Freed], path: Path, branch: str, because: str) -> None:
    for one in freed:
        print(
            f"fr: the `{branch}` worktree registered at {one.held} is not on this host "
            f"({because}); fr detached that entry at {one.sha[:12]} and uses {path}. "
            "Uncommitted files there stay there",
            file=sys.stderr,
        )


def _git(root: Path, entry: Path, *args: str) -> str | None:
    """git's answer for the worktree *entry* registers; None when it has none."""
    from fr.git import GitUnavailableError, git_answer

    try:
        done = git_answer(root, "--git-dir", str(entry), *args)
    except GitUnavailableError, subprocess.SubprocessError, UnicodeDecodeError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _ref(branch: str) -> str:
    return f"refs/heads/{branch}"


def _holds(root: Path, entry: Path, branch: str) -> bool:
    """Whether git counts *branch* as in use by *entry*: checked out, or being rebased or
    bisected, which detaches HEAD and names the branch in a file."""
    if _git(root, entry, "symbolic-ref", "--quiet", "HEAD") == _ref(branch):
        return True
    names = {"rebase-merge/head-name": _ref(branch), "rebase-apply/head-name": _ref(branch),
             "BISECT_START": branch}  # fmt: skip
    return any(_read(entry / name) == want for name, want in names.items())


def _is_leftover_of(entry: Path, record: Path, path: Path) -> bool:
    recorded = entry / record
    return (
        recorded.resolve() == (path / ".git").resolve()
        and _not_here(recorded)
        and not _locked(entry)
    )


def _entries(root: Path) -> Iterator[tuple[Path, Path]]:
    """Each registration's admin directory and the `.git` path it records, as written."""
    from fr.artifacts import paths

    common = paths._common_dir(Path(root))
    if common is None:
        return
    for entry in sorted((common / "worktrees").glob("*")):
        recorded = _read(entry / "gitdir")
        if recorded:
            yield entry, Path(recorded)


def _read(path: Path) -> str | None:
    """A file git wrote, stripped; a path in it need not be UTF-8."""
    try:
        return os.fsdecode(path.read_bytes()).strip()
    except OSError:
        return None


def _not_here(path: Path) -> bool:
    """Whether *path* is really absent on this host: a path this user may not look at (a
    worktree in another account's home) is not."""
    try:
        path.lstat()
    except FileNotFoundError, NotADirectoryError:
        return True
    except OSError:
        return False
    return False


def _locked(entry: Path) -> bool:
    return (entry / "locked").exists()
