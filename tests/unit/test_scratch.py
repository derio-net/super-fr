"""`fr.scratch`: a detached temporary worktree and the removal of stale ones (spec
2026-12-batch-epic-write-isolation R11), on a real repository whose `post-checkout` hook would
leave a file."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fr import scratch

from tests.unit.settings_repo import git, make_repo

PREFIX = "fr-scratch-test-"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(scratch, "scratch_root", lambda: (tmp_path / "tmp").resolve())
    (tmp_path / "tmp").mkdir()
    root = make_repo(tmp_path)
    (root / "kept.txt").write_text("committed\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "kept")
    hook = root / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch {tmp_path}/hook-ran\n")
    hook.chmod(0o755)
    return root


def _registered(root: Path) -> list[str]:
    listed = git(root, "worktree", "list", "--porcelain").splitlines()
    return [line.removeprefix("worktree ") for line in listed if line.startswith("worktree ")]


def _dead_pid() -> int:
    done = subprocess.Popen([sys.executable, "-c", ""])
    done.wait()
    return done.pid


def test_it_is_detached_at_the_commit_and_runs_no_hook(repo: Path, tmp_path: Path) -> None:
    before = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "commit", "-q", "--allow-empty", "-m", "later")
    with (
        scratch.detached_worktree(repo, before, PREFIX) as one,
        scratch.detached_worktree(repo, before, PREFIX) as two,
    ):
        assert one != two, "two in one process do not collide"
        assert git(one, "rev-parse", "HEAD").strip() == before
        assert git(one, "branch", "--show-current").strip() == ""
        assert (one / "kept.txt").read_text() == "committed\n"
        assert str(one) in _registered(repo)
    assert not one.exists() and not two.exists()
    assert _registered(repo) == [str(repo.resolve())]
    assert not (tmp_path / "hook-ran").exists()


@pytest.mark.parametrize("raised", [ValueError, KeyboardInterrupt])
def test_it_is_gone_when_the_body_raises(repo: Path, raised: type[BaseException]) -> None:
    with pytest.raises(raised), scratch.detached_worktree(repo, "HEAD", PREFIX) as path:
        raise raised
    assert not path.exists()
    assert _registered(repo) == [str(repo.resolve())]


def test_a_commit_that_is_not_there_leaves_nothing(repo: Path) -> None:
    with (
        pytest.raises(RuntimeError, match="worktree add"),
        scratch.detached_worktree(repo, "f" * 40, PREFIX),
    ):
        pytest.fail("no worktree was made")
    assert list(scratch.scratch_root().iterdir()) == []


def test_only_the_stale_ones_of_the_prefix_are_removed(repo: Path, tmp_path: Path) -> None:
    dead, top = _dead_pid(), scratch.scratch_root()
    stale = [top / f"{PREFIX}{dead}", top / f"{PREFIX}{dead}-ab_1"]
    kept = [
        top / f"{PREFIX}{os.getpid()}-ab_1",  # its process lives
        top / f"fr-other-{dead}-ab_1",  # another caller's
        tmp_path / f"{PREFIX}{dead}-ab_1",  # a person's worktree, not in the temporary directory
    ]
    for path in (*stale, *kept):
        git(repo, "worktree", "add", "-q", "--detach", str(path), "HEAD")
    scratch.prune_stale(repo, PREFIX)
    assert not any(p.exists() for p in stale)
    assert all(p.exists() for p in kept)
    assert set(_registered(repo)) == {str(repo.resolve()), *(str(p.resolve()) for p in kept)}


def test_one_whose_directory_is_not_here_is_left_registered(repo: Path) -> None:
    """Review p1-r4: a container and its host share the registrations, and neither sees the
    other's processes nor temporary directory. git forgets a dead one by itself."""
    theirs = scratch.scratch_root() / f"{PREFIX}{_dead_pid()}-theirs"
    git(repo, "worktree", "add", "-q", "--detach", str(theirs), "HEAD")
    away = theirs.rename(theirs.with_name("in-the-container"))
    scratch.prune_stale(repo, PREFIX)
    assert str(theirs) in _registered(repo)
    assert git(away, "rev-parse", "HEAD") == git(repo, "rev-parse", "HEAD")


def test_one_killed_while_git_was_making_it_is_forgotten_too(repo: Path) -> None:
    """Lens l-errors-r3: git holds the entry locked until the checkout is complete, and neither
    prunes a locked one itself nor removes it for a single `--force`."""
    left = scratch.scratch_root() / f"{PREFIX}{_dead_pid()}-half"
    git(repo, "worktree", "add", "-q", "--detach", str(left), "HEAD")
    (repo / ".git" / "worktrees" / left.name / "locked").write_text("initializing\n")
    scratch.prune_stale(repo, PREFIX)
    assert not left.exists()
    assert _registered(repo) == [str(repo.resolve())]


def test_what_a_link_of_that_name_leads_to_is_never_removed(repo: Path, tmp_path: Path) -> None:
    left = scratch.scratch_root() / f"{PREFIX}{_dead_pid()}-link"
    git(repo, "worktree", "add", "-q", "--detach", str(left), "HEAD")
    theirs = left.rename(tmp_path / "somebodys")
    left.symlink_to(theirs)
    scratch.prune_stale(repo, PREFIX)
    assert (theirs / "kept.txt").read_text() == "committed\n"
