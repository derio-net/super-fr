"""Git's registrations of worktrees whose folder is gone, cleared one at a time.

`git worktree add` refuses a path that is "missing but already registered", and a branch that
any registration holds, its folder there or not. Never a global `git worktree prune` (review
pr1431-n1): in a devcontainer the host's other worktrees are not mounted, so a prune would
deregister every one of them. A locked entry is left alone, as prune leaves it."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path


def forget_stale_entry(root: Path, path: Path) -> None:
    """Clear the registration of the worktree at *path* when it is gone, and no other. In a
    container a relative record is left alone: read from the mounted clone it can name the
    container's own path, while the entry is still the host's live worktree (review d-r12)."""
    from fr.isolation import where

    want = (path / ".git").resolve()
    for entry, record in _entries(root):
        recorded = entry / record
        if recorded.resolve() != want or not _not_here(recorded) or _locked(entry):
            continue
        if record.is_absolute() or not where.container_evidence():
            shutil.rmtree(entry, ignore_errors=True)


def release_absent_holder(
    root: Path,
    path: Path,
    branch: str,
    *,
    because: str,
    ours: Callable[[Path], bool] = lambda held: True,
) -> None:
    """Free *branch*, wanted at *path*, from a registration whose folder this host does not
    have and that *ours* accepts. Said on stderr, with the folder and *because*.

    The entry is detached at its commit, never deleted. The folder may still be somewhere (a
    container's home, a disk not mounted), and its `.git` file names that entry: deleted, git
    would give the same name to a new worktree, and two working trees would share one index,
    each undoing the other's commits (review d-r1). Detached, it keeps its own.

    Never inside a container: there a missing path may be the host's live worktree (review
    pr1431-n1)."""
    from fr.git import GitUnavailableError, git_answer
    from fr.isolation import where

    if where.container_evidence():
        return
    for entry, record in _entries(root):
        # a relative record (`worktree.useRelativePaths`) is relative to the entry (d-r9)
        held = (entry / record).parent
        if not ours(held) or not _not_here(held) or _locked(entry):
            continue
        own = ("--git-dir", str(entry))
        try:
            head = git_answer(root, *own, "symbolic-ref", "--quiet", "HEAD").stdout.strip()
            sha = git_answer(root, *own, "rev-parse", "--verify", "--quiet", "HEAD").stdout.strip()
            if head != f"refs/heads/{branch}" or not sha:
                continue
            done = git_answer(root, *own, "update-ref", "--no-deref", "HEAD", sha)
        except GitUnavailableError:
            return  # the caller's own `worktree add` says what is wrong with git
        if done.returncode == 0:
            print(
                f"fr: the `{branch}` worktree registered at {held} is not on this host "
                f"({because}); fr detached that entry at {sha[:12]} and uses {path}. "
                "Uncommitted files there stay there",
                file=sys.stderr,
            )


def _entries(root: Path) -> Iterator[tuple[Path, Path]]:
    """Each registration's admin directory and the `.git` path it records, as written."""
    from fr.artifacts import paths

    common = paths._common_dir(Path(root))
    if common is None:
        return
    for entry in sorted((common / "worktrees").glob("*")):
        try:
            yield entry, Path((entry / "gitdir").read_text().strip())
        except OSError:
            continue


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
