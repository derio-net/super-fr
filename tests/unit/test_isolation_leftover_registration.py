"""A workspace folder deleted by hand leaves git's registration behind; once gc has retired
fr's record, `up` must still open the branch (gh#2237), and never at the cost of a worktree
that is there."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.runner import subprocess_runner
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
    made = make_repo(tmp_path)
    _git(made, "config", "user.name", "t")  # CI has no identity of its own
    _git(made, "config", "user.email", "t@example.invalid")
    return made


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


def test_a_leftover_recorded_with_a_relative_path_is_found(repo: Path) -> None:
    _git(repo, "config", "worktree.useRelativePaths", "true")
    _reaped(repo)
    assert HostWorktreeTarget(repo).up(profile=None, branch=BRANCH).worktree.is_dir()


@pytest.mark.parametrize("custom", [False, True], ids=["own-path", "elsewhere"])
def test_in_a_container_a_missing_folder_may_be_the_hosts(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, custom: bool
) -> None:
    """The two may share a home, so even `up`'s own path can be the host's live worktree."""
    gone = _reaped(repo, tmp_path / "custom" if custom else None)
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: True)
    with pytest.raises(IsolationError, match="worktree remove"):
        HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    assert f"[{BRANCH}]" in _git(repo, "worktree", "list") and not gone.exists()


def test_the_registration_of_another_branch_at_the_path_is_kept(repo: Path, tmp_path: Path) -> None:
    held = tmp_path / "shared"
    _git(repo, "worktree", "add", "-q", "-b", "other", str(held))
    held.rename(tmp_path / "aside")
    with pytest.raises(IsolationError, match="worktree remove"):
        HostWorktreeTarget(repo).up(profile=None, branch=BRANCH, path=held)
    (tmp_path / "aside").rename(held)
    assert _git(held, "symbolic-ref", "--short", "HEAD") == "other"


def _bisecting(repo: Path, path: Path | None) -> None:
    """A workspace deleted after `git bisect start`, which leaves HEAD on the branch."""
    target = HostWorktreeTarget(repo)
    made = target.up(profile=None, branch=BRANCH, path=path).worktree
    _git(made, "bisect", "start")
    shutil.rmtree(made)
    target.gc()


def _rebasing(repo: Path, path: Path | None) -> None:
    """A workspace deleted in the middle of a conflicted rebase, its record retired."""
    target = HostWorktreeTarget(repo)
    made = target.up(profile=None, branch=BRANCH, path=path).worktree
    for where, text in ((made, "ours"), (repo, "theirs")):
        (where / "f").write_text(text)
        _git(where, "add", "f")
        _git(where, "commit", "-qm", text)
    main = _git(repo, "symbolic-ref", "--short", "HEAD")
    stopped = subprocess.run(["git", "-C", str(made), "rebase", main], capture_output=True)
    assert stopped.returncode != 0
    shutil.rmtree(made)
    target.gc()


def _printed(refused: pytest.ExceptionInfo[IsolationError]) -> str:
    return str(refused.value).rsplit("`", 2)[1]


@pytest.mark.parametrize("custom", [False, True], ids=["own-path", "elsewhere"])
@pytest.mark.parametrize("busy", [_rebasing, _bisecting])
def test_the_printed_command_frees_a_branch_in_the_middle_of_something(
    repo: Path, tmp_path: Path, busy: Callable[[Path, Path | None], None], custom: bool
) -> None:
    busy(repo, tmp_path / "custom" if custom else None)
    with pytest.raises(IsolationError) as refused:
        HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    subprocess.run(_printed(refused), shell=True, check=True)
    assert HostWorktreeTarget(repo).up(profile=None, branch=BRANCH).worktree.is_dir()


def test_the_printed_command_never_deletes_a_folder_that_is_there(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Printed in a container, run on the host, where the folder is live."""
    made = HostWorktreeTarget(repo).up(profile=None, branch=BRANCH).worktree
    (made / "work").write_text("unsaved")
    made.rename(tmp_path / "aside")
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: True)
    with pytest.raises(IsolationError) as refused:
        HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    (tmp_path / "aside").rename(made)
    assert subprocess.run(_printed(refused), shell=True, capture_output=True).returncode != 0
    assert (made / "work").read_text() == "unsaved"


def test_the_printed_command_works_for_a_locked_one_behind_a_link(
    repo: Path, tmp_path: Path
) -> None:
    """git knows the worktree by the path it recorded, not by where a link leads now."""
    old = tmp_path / "old disk"
    HostWorktreeTarget(repo).up(profile=None, branch=BRANCH, path=old / "w")
    _git(repo, "worktree", "lock", str(old / "w"))
    old.rename(tmp_path / "new")
    shutil.rmtree(tmp_path / "new" / "w")
    old.symlink_to(tmp_path / "new")
    with pytest.raises(IsolationError) as refused:
        HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    subprocess.run(_printed(refused), shell=True, check=True)
    assert HostWorktreeTarget(repo).up(profile=None, branch=BRANCH).worktree.is_dir()


@pytest.mark.parametrize("custom", [False, True], ids=["own-path", "elsewhere"])
def test_a_folder_that_was_moved_never_shares_the_new_worktrees_index(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], custom: bool
) -> None:
    path = tmp_path / "custom" if custom else None
    made = HostWorktreeTarget(repo).up(profile=None, branch=BRANCH, path=path).worktree
    (made / "staged").write_text("work")
    _git(made, "add", "staged")
    moved = made.rename(tmp_path / "moved")
    new = HostWorktreeTarget(repo).up(profile=None, branch=BRANCH).worktree
    assert str(made) in capsys.readouterr().err
    (new / "f").write_text("new")
    _git(new, "add", "f")
    _git(new, "commit", "-qm", "new")
    assert _git(moved, "status", "--porcelain") == "A  staged"
    assert _git(moved, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
    assert _git(new, "status", "--porcelain") == ""


def test_a_failing_hook_leaves_the_branch_to_the_worktree_it_left(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """git makes the worktree, then exits with the post-checkout hook's code."""
    gone = _reaped(repo)
    hook = repo / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    with pytest.raises(IsolationError):
        HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    assert f"registered at {gone}" in capsys.readouterr().err
    again = HostWorktreeTarget(repo).up(profile=None, branch=BRANCH)
    assert _git(again.worktree, "symbolic-ref", "--short", "HEAD") == BRANCH


@pytest.mark.parametrize("custom", [False, True], ids=["own-path", "elsewhere"])
def test_a_failed_add_puts_the_registration_back(repo: Path, tmp_path: Path, custom: bool) -> None:
    """A disk that was only unmounted: its folder comes back to an intact registration."""
    made = (
        HostWorktreeTarget(repo)
        .up(profile=None, branch=BRANCH, path=tmp_path / "custom" if custom else None)
        .worktree
    )
    (made / "staged").write_text("work\n")
    _git(made, "add", "staged")
    made.rename(tmp_path / "aside")

    def failing(argv: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        if argv[:3] == ["git", "worktree", "add"]:
            return subprocess.CompletedProcess(argv, 128, "", "fatal: Permission denied")
        return subprocess_runner(argv, **kw)

    with pytest.raises(IsolationError, match="Permission denied"):
        HostWorktreeTarget(repo, runner=failing).up(
            profile=None, branch=BRANCH, path=None if not custom else tmp_path / "new"
        )
    (tmp_path / "aside").rename(made)
    assert _git(made, "symbolic-ref", "--short", "HEAD") == BRANCH
    assert _git(made, "status", "--porcelain") == "A  staged"
    assert _git(repo, "worktree", "list", "--porcelain").count("worktree ") == 2


def test_a_registration_whose_path_is_not_utf8_does_not_stop_up(repo: Path, tmp_path: Path) -> None:
    _git(repo, "worktree", "add", "-q", "-b", "other", str(tmp_path / "other"))
    (entry,) = (repo / ".git" / "worktrees").iterdir()
    (entry / "gitdir").write_bytes(b"/nowhere/caf\xe9/.git\n")
    assert HostWorktreeTarget(repo).up(profile=None, branch=BRANCH).worktree.is_dir()
