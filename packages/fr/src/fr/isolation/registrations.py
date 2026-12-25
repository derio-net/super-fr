"""Git's registrations of worktrees whose folder is gone, cleared one at a time.

`git worktree add` refuses a path that is "missing but already registered", and a branch that
any registration holds, its folder there or not. Never a global `git worktree prune` (review
pr1431-n1): in a devcontainer the host's other worktrees are not mounted, so a prune would
deregister every one of them. A locked entry is left alone, as prune leaves it.

A workspace's entry is never deleted, only detached. Its folder may still be somewhere (moved,
in a container's home, on a disk not mounted), and the folder's `.git` file names the entry:
deleted, git would give the same name to the new worktree, and two working trees would share
one index, each undoing the other's commits (review d-r1). git forgets a detached entry whose
folder stays away by itself, in its own time (`gc.worktreePruneExpire`)."""

from __future__ import annotations

import contextlib
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple


class _Freed(NamedTuple):
    entry: Path
    record: Path  # as it was written
    sha: str


def forget_stale_entry(root: Path, path: Path) -> None:
    """Delete the registration of the worktree at *path* when it is gone, and no other: for a
    path only fr's own worktrees use. In a container a relative record is left alone: read
    from the mounted clone it can name the container's own path, while the entry is still the
    host's live worktree (review d-r12)."""
    from fr.isolation import where

    for entry, record in _entries(root):
        recorded = entry / record
        if not _same(recorded, path / ".git") or not _not_here(recorded) or _locked(entry):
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
    """Around the `git worktree add` of *branch* at *path* (gh#2237): a registration that
    holds *branch* for a folder that is gone is detached, which is said. When the body made no
    worktree it is put back, so a disk that was only unmounted finds it again.

    Nothing is done in a container: there a missing path may be the host's live worktree
    (review pr1431-n1), at the very same path when the two share a home."""
    path = path.absolute()
    freed = _detach_holders(root, branch, lambda held: True)
    for one in freed:
        if _same(one.entry / one.record, path / ".git"):  # git wants the path itself free too
            _write_record(one.entry, path.with_name(f"{path.name}.was-{one.entry.name}") / ".git")
    try:
        yield
    finally:  # a failing post-checkout hook fails the add and leaves the worktree made
        if _not_here(path / ".git"):
            for one in freed:
                _write_record(one.entry, one.record)
                _git(root, one.entry, "symbolic-ref", "HEAD", _ref(branch))
        else:
            _say(freed, path, branch, "its folder is gone")


def leftover_advice(root: Path, path: Path, branch: str) -> str:
    """What to run when a registration fr will not touch is in the way: the one of a missing
    folder at *path*, or of one that holds *branch*. Empty when there is none. Never with
    `--force`: without it git refuses a folder that turns out to be there with work in it."""
    git = f"git -C {shlex.quote(str(root))} worktree"
    lines = []
    for entry, record in _entries(root):
        held = (entry / record).parent
        if not _not_here(held) or not (
            _same(entry / record, path / ".git") or _holds(root, entry, branch)
        ):
            continue
        # git knows an absolute record by its own spelling, links and all
        name = shlex.quote(str(held if record.is_absolute() else held.resolve()))
        unlock = f"{git} unlock {name} && " if _locked(entry) else ""
        lines.append(
            f"\ngit still registers a worktree at {held}, which is not here. If that folder is "
            "gone for good (not on a disk that is not mounted, nor on another host that shares "
            f"this clone), clear that registration alone: `{unlock}{git} remove {name}`"
        )
    return "".join(lines)


def _detach_holders(root: Path, branch: str, ours: Callable[[Path], bool]) -> list[_Freed]:
    """Detach, at its commit, each entry that has *branch* checked out in a folder this host
    does not have. One in the middle of a rebase or bisect is left: its state is work, and `HEAD` alone
    does not free the branch. Never inside a container (review pr1431-n1)."""
    from fr.isolation import where

    freed: list[_Freed] = []
    if where.container_evidence():
        return freed
    for entry, record in _entries(root):
        # a relative record (`worktree.useRelativePaths`) is relative to the entry (d-r9)
        held = (entry / record).parent
        if not ours(held) or not _not_here(held) or _locked(entry) or _busy(entry, branch):
            continue
        sha = _git(root, entry, "rev-parse", "--verify", "--quiet", "HEAD")
        if not sha or _git(root, entry, "symbolic-ref", "--quiet", "HEAD") != _ref(branch):
            continue
        if _git(root, entry, "update-ref", "--no-deref", "HEAD", sha) is not None:
            freed.append(_Freed(entry, record, sha))
    return freed


def _say(freed: list[_Freed], path: Path, branch: str, because: str) -> None:
    for one in freed:
        print(
            f"fr: the `{branch}` worktree registered at {(one.entry / one.record).parent} is not "
            f"on this host ({because}); fr detached that entry at {one.sha[:12]} and uses "
            f"{path}. If the folder is still somewhere, its uncommitted files stay in it, off "
            "the branch",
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
    """Whether git counts *branch* as in use by *entry*."""
    head = _git(root, entry, "symbolic-ref", "--quiet", "HEAD")
    return head == _ref(branch) or _busy(entry, branch)


def _busy(entry: Path, branch: str) -> bool:
    """Whether *entry* is rebasing or bisecting *branch*, which git reads from a file."""
    names = {"rebase-merge/head-name": _ref(branch), "rebase-apply/head-name": _ref(branch),
             "BISECT_START": branch}  # fmt: skip
    return any(_read(entry / name) == want for name, want in names.items())


def _same(a: Path, b: Path) -> bool:
    return a.resolve() == b.resolve()


def _write_record(entry: Path, record: Path) -> None:
    """Say where *entry*'s worktree is, as gitrepository-layout(5) has a moved one's edited."""
    with contextlib.suppress(OSError):  # git then refuses the path, naming it
        (entry / "gitdir").write_bytes(os.fsencode(record) + b"\n")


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
