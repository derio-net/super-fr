"""A temporary, detached linked worktree of a repository, and the removal of the ones a killed
process left (spec 2026-12-batch-epic-write-isolation R11).

Each caller has a name prefix of its own. The name carries the pid of the process that made
the worktree, which is what tells one left behind from one in use. No git call here runs a
hook of the repository, and a worktree is only ever removed by its own path."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fr.git import git_env

SCRATCH_GIT_CONFIG: tuple[str, ...] = ("-c", "core.hooksPath=/dev/null")
"""Every git call that builds or removes a scratch runs no hook of the repo's (a
post-checkout hook would run on `worktree add`, review p3-r7)."""

_OWNED_NAME = re.compile(r"(\d+)(?:-\w+)?")
"""What follows the prefix in a scratch's name: the pid, and what tells two of one process
apart."""


class ScratchError(RuntimeError):
    """A git call that builds or changes a scratch failed, in git's own words."""


def scratch_root() -> Path:
    return Path(tempfile.gettempdir()).resolve()


def _env() -> dict[str, str]:
    """The scratch's git environment: no LFS smudge, so `worktree add` downloads nothing."""
    return git_env({"GIT_LFS_SKIP_SMUDGE": "1"})


def run_git(root: Path, *argv: str, stdin: bytes | None = None) -> bytes:
    """git in *root* as a scratch is built: no hook, no smudge. `ScratchError` with git's
    words when it fails."""
    proc = subprocess.run(
        ["git", *SCRATCH_GIT_CONFIG, "-C", str(root), *argv],
        input=stdin,
        capture_output=True,
        check=False,
        env=_env(),
    )
    if proc.returncode != 0:
        raise ScratchError(
            f"git {' '.join(argv)} failed: {proc.stderr.decode(errors='replace').strip()}"
        )
    return proc.stdout


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _scratch_pid(path: Path, prefix: str) -> int | None:
    """The pid a scratch worktree's name carries, or None when *path* is no scratch of
    *prefix*."""
    owned = _OWNED_NAME.fullmatch(path.name.removeprefix(prefix))
    if not path.name.startswith(prefix) or owned is None:
        return None
    try:
        if path.parent.resolve() != scratch_root():
            return None
    except OSError:
        return None
    return int(owned[1])


def _remove(repo_root: Path, path: Path) -> None:
    """Remove the scratch worktree at *path* and its registration, and nothing else.

    Never a global `git worktree prune` (review p3-r2, pr1431-n1): in a devcontainer the
    host's other worktrees are not mounted, so a prune would deregister every one of
    them. The registration is cleared by its own path, as the quiet `fr` worktree's is."""
    from fr.isolation.registrations import forget_stale_entry

    subprocess.run(
        ["git", *SCRATCH_GIT_CONFIG, "-C", str(repo_root), "worktree", "remove", "--force"]
        + [str(path)],
        capture_output=True,
        check=False,
        env=_env(),
    )
    shutil.rmtree(path, ignore_errors=True)
    forget_stale_entry(repo_root, path)


def prune_stale(repo_root: Path, prefix: str) -> None:
    """Remove each registered scratch worktree of *prefix* whose process is gone (one killed
    before its `finally`), one by one, by its own path. One whose directory is not here is left:
    a container shares the registrations with its host, not its processes or its temporary
    directory, so it may be in use there. git forgets a dead one by itself."""
    from fr.artifacts.paths import _common_dir

    common = _common_dir(Path(repo_root))
    if common is None:
        return
    for entry in sorted((common / "worktrees").glob("*")):
        try:
            recorded = Path((entry / "gitdir").read_text().strip())
        except OSError:
            continue
        wt = recorded.parent
        pid = _scratch_pid(wt, prefix)
        if pid is None or _alive(pid) or not wt.is_dir():
            continue
        _remove(repo_root, wt)


@contextmanager
def detached_worktree(repo_root: Path, commit: str, prefix: str) -> Iterator[Path]:
    """A detached worktree of *repo_root* at *commit* in the temporary directory, removed when
    the block ends, an exception included. The stale ones of *prefix* are removed first."""
    repo_root = Path(repo_root).resolve()
    prune_stale(repo_root, prefix)
    path = Path(tempfile.mkdtemp(prefix=f"{prefix}{os.getpid()}-", dir=scratch_root()))
    try:
        run_git(repo_root, "worktree", "add", "-q", "--detach", str(path), commit)
        yield path
    finally:
        _remove(repo_root, path)
