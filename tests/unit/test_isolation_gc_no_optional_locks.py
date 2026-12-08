"""The gc sweep's `git status` calls take no optional locks (spec
2026-12-02-test-flakes R1, #1719).

A plain `git status` refreshes a stat-stale index and rewrites it under
`index.lock`; run by a background sweep in a workspace someone is committing in,
it makes that commit fail. `git --no-optional-locks status` reads the index
without writing it. Three calls are covered: the merged-and-clean check, the
reap hazard and the preserve stage's porcelain read.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from fr.isolation import preserve
from fr.isolation.gc import GcSweeper
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.types import IsolationState

from tests.unit.test_isolation import make_repo_with_origin

_BRANCH = "feat/locks"
# An explicit identity: a CI runner has no configured one and cannot derive one
# from its host name, so a commit without it exits 128.
_ID = ["-c", "user.email=t@t", "-c", "user.name=t"]


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *_ID, "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout


class Recorder:
    """A real-git runner that records every argv it is given."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv, cwd=None, **kw):
        self.calls.append(list(argv))
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True)

    def status_argvs(self) -> list[list[str]]:
        return [c for c in self.calls if len(c) > 1 and c[0] == "git" and "status" in c]


def _workspace(tmp_path: Path, monkeypatch) -> tuple[Path, Path, IsolationState]:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    repo, _origin = make_repo_with_origin(tmp_path)
    wt = tmp_path / "wt"
    _git(repo, "worktree", "add", "-q", "-b", _BRANCH, str(wt))
    (wt / "feature.txt").write_text("feature\n")
    _git(wt, "add", "feature.txt")
    _git(wt, "commit", "-qm", "feature")
    state = IsolationState(
        repo_root=repo.resolve(),
        branch=_BRANCH,
        worktree=wt,
        profile="host",
        target="worktree",
        created_at="2026-12-02T00:00:00+00:00",
        base_sha=_git(repo, "rev-parse", "main").strip(),
    )
    return repo, wt, state


def _assert_no_optional_locks(argvs: list[list[str]]) -> None:
    assert argvs, "no git status call was recorded"
    for argv in argvs:
        assert argv[:2] == ["git", "--no-optional-locks"], argv


def test_the_merged_and_clean_check_takes_no_optional_locks(tmp_path, monkeypatch) -> None:
    repo, _wt, state = _workspace(tmp_path, monkeypatch)
    runner = Recorder()
    target = HostWorktreeTarget(repo, runner=runner, gc_spawner=lambda _r, _m: None)
    GcSweeper(target)._merged_by_content(state)
    _assert_no_optional_locks(runner.status_argvs())


def test_the_reap_hazard_status_takes_no_optional_locks(tmp_path, monkeypatch) -> None:
    repo, _wt, state = _workspace(tmp_path, monkeypatch)
    runner = Recorder()
    target = HostWorktreeTarget(repo, runner=runner, gc_spawner=lambda _r, _m: None)
    target._reap_hazard(state)
    _assert_no_optional_locks(runner.status_argvs())


def test_the_preserve_porcelain_takes_no_optional_locks(tmp_path, monkeypatch) -> None:
    _repo, wt, _state = _workspace(tmp_path, monkeypatch)
    runner = Recorder()
    preserve._porcelain(runner, wt)
    _assert_no_optional_locks(runner.status_argvs())


def test_the_sweeps_status_leaves_a_stat_stale_index_untouched(tmp_path, monkeypatch) -> None:
    repo, wt, state = _workspace(tmp_path, monkeypatch)
    _git(repo, "push", "-q", "origin", f"{_BRANCH}:main")
    _git(repo, "fetch", "-q", "origin")
    # `.git` in a linked worktree is a file: ask git where its index is.
    index = (wt / _git(wt, "rev-parse", "--git-path", "index").strip()).resolve()
    tracked = wt / "feature.txt"

    def touch_forward() -> None:
        st = tracked.stat()
        os.utime(tracked, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))

    def snapshot() -> tuple[bytes, int]:
        return index.read_bytes(), index.stat().st_mtime_ns

    # Control: a plain `git status` rewrites an index whose stat data is stale.
    touch_forward()
    before = snapshot()
    _git(wt, "status", "--porcelain")
    assert snapshot() != before, "setup: a plain git status must refresh the index"

    # The sweep's own call must not.
    touch_forward()
    before = snapshot()
    runner = Recorder()
    target = HostWorktreeTarget(repo, runner=runner, gc_spawner=lambda _r, _m: None)
    GcSweeper(target)._merged_by_content(state)
    assert runner.status_argvs(), "the sweep never reached git status"
    assert snapshot() == before
