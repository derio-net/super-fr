"""A workspace folder deleted by hand leaves git's registration behind; once gc has retired
fr's record, `up` must still open the branch (gh#2237), and never at the cost of a worktree
that is there."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.types import IsolationError, load_state

from tests.unit.test_isolation import make_repo

BRANCH = "feat/x"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: False)
    return make_repo(tmp_path)


def _reaped(repo: Path, path: Path | None = None) -> Path:
    """The folder of a workspace deleted by hand, its record retired by gc."""
    target = HostWorktreeTarget(repo)
    made = target.up(profile=None, branch=BRANCH, path=path).worktree
    shutil.rmtree(made)
    target.gc()
    assert load_state(repo, BRANCH) is None
    return made


def test_up_opens_the_branch_again_after_gc(repo: Path) -> None:
    gone = _reaped(repo)
    again = HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    assert again.worktree == gone
    assert _git(again.worktree, "symbolic-ref", "--short", "HEAD") == BRANCH


def test_up_opens_a_branch_a_folder_elsewhere_held(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gone = _reaped(repo, tmp_path / "custom")
    again = HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    assert again.worktree != gone
    assert _git(again.worktree, "symbolic-ref", "--short", "HEAD") == BRANCH
    assert str(gone) in capsys.readouterr().err  # said, never silent


@pytest.mark.parametrize("leftover", [False, True], ids=["alone", "beside-a-leftover"])
def test_a_registration_whose_folder_exists_is_not_touched(
    repo: Path, tmp_path: Path, leftover: bool
) -> None:
    other = tmp_path / "other"
    _git(repo, "worktree", "add", "-q", "-b", "other", str(other))
    if leftover:
        _reaped(repo)
        assert HostWorktreeTarget(repo).up(profile=None, branch=BRANCH).worktree.is_dir()
    with pytest.raises(IsolationError, match="other"):
        HostWorktreeTarget(repo).up(profile=None, branch="other")
    assert _git(other, "symbolic-ref", "--short", "HEAD") == "other"


def test_another_branchs_leftover_is_not_touched(repo: Path, tmp_path: Path) -> None:
    unmounted = tmp_path / "unmounted"
    _git(repo, "worktree", "add", "-q", "-b", "other", str(unmounted))
    unmounted.rename(tmp_path / "aside")
    _reaped(repo)
    HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    (tmp_path / "aside").rename(unmounted)
    assert _git(unmounted, "symbolic-ref", "--short", "HEAD") == "other"


@pytest.mark.parametrize("custom", [False, True], ids=["own-path", "elsewhere"])
def test_a_locked_leftover_is_kept(repo: Path, tmp_path: Path, custom: bool) -> None:
    path = tmp_path / "custom" if custom else None
    made = HostWorktreeTarget(repo).up(profile=None, branch=BRANCH, path=path).worktree
    _git(repo, "worktree", "lock", str(made))
    shutil.rmtree(made)
    HostWorktreeTarget(repo).gc()
    with pytest.raises(IsolationError):
        HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    assert str(made) in _git(repo, "worktree", "list")


def test_in_a_container_a_missing_folder_elsewhere_may_be_the_hosts(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gone = _reaped(repo, tmp_path / "custom")
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: True)
    with pytest.raises(IsolationError, match="custom"):
        HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    assert f"[{BRANCH}]" in _git(repo, "worktree", "list") and not gone.exists()


def test_a_leftover_recorded_with_a_relative_path_is_found(repo: Path) -> None:
    _git(repo, "config", "worktree.useRelativePaths", "true")
    _reaped(repo)
    assert HostWorktreeTarget(repo).up(profile=None, branch=BRANCH).worktree.is_dir()


def test_in_a_container_a_relative_record_may_be_the_hosts(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(repo, "config", "worktree.useRelativePaths", "true")
    _reaped(repo)
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: True)
    with pytest.raises(IsolationError, match="already registered"):
        HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)


def test_in_a_container_its_own_leftover_is_cleared(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: True)
    _reaped(repo)
    assert HostWorktreeTarget(repo).up(profile=None, branch=BRANCH).worktree.is_dir()
