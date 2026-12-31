"""The landings a branch requires (spec 2026-12-batch-prerequisite-ancestry R7, R8, R15).

One test per row of the spec's function table for `fr.isolation.requires`, over real
throwaway repositories in tmp_path (no network, fictional names). The record lives in
the clone's git configuration, so every worktree reads it and `git branch -D` drops it.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.isolation import requires
from fr.isolation.requires import Landing, RequiresError
from fr.isolation.runner import subprocess_runner
from fr.isolation.types import carried_state, save_state

_ID = ["-c", "user.email=t@t", "-c", "user.name=t"]
BRANCH = "feat/x.y"


@pytest.fixture(autouse=True)
def _hermetic_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = tmp_path / "gitcfg"
    cfg.mkdir()
    (cfg / "global").write_text("")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg / "global"))


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *_ID, *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, name: str) -> str:
    (repo / name).write_text(f"{name}\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", name)
    return _git(repo, "rev-parse", "HEAD")


def _repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    _commit(repo, "README.md")
    return repo


def _values(repo: Path, branch: str = BRANCH) -> list[str]:
    res = subprocess.run(
        ["git", "-C", str(repo), "config", "--get-all", f"branch.{branch}.fr-requires"],
        capture_output=True,
        text=True,
    )
    return res.stdout.splitlines()


# ---------- record ----------


def test_record_adds_only_the_landings_not_there_and_keeps_each_label(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    a = _commit(repo, "a")
    b = _commit(repo, "b")

    added = requires.record(repo, BRANCH, [Landing(a, "batch-1")])
    again = requires.record(repo, BRANCH, [Landing(a, "batch-other"), Landing(b, "batch-2")])

    assert added == (Landing(a, "batch-1"),)
    assert again == (Landing(b, "batch-2"),)
    assert _values(repo) == [f"{a} batch-1", f"{b} batch-2"]
    assert requires.required(repo, BRANCH) == (Landing(a, "batch-1"), Landing(b, "batch-2"))


def test_record_writes_the_start_before_the_branch_exists(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    a = _git(repo, "rev-parse", "HEAD")

    requires.record(repo, BRANCH, [Landing(a, "batch-1")], start=a)

    assert _git(repo, "branch", "--list", BRANCH) == ""
    assert requires.fr_start(repo, BRANCH) == a
    assert requires.required(repo, BRANCH) == (Landing(a, "batch-1"),)


def test_the_record_is_seen_from_a_linked_worktree_and_goes_with_the_branch(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    a = _git(repo, "rev-parse", "HEAD")
    _git(repo, "branch", BRANCH)
    requires.record(repo, BRANCH, [Landing(a, "batch-1")], start=a)
    wt = tmp_path / "wt"
    _git(repo, "worktree", "add", "-q", str(wt), BRANCH)

    assert requires.required(wt, BRANCH) == (Landing(a, "batch-1"),)

    _git(repo, "worktree", "remove", str(wt))
    _git(repo, "branch", "-q", "-D", BRANCH)
    assert requires.required(repo, BRANCH) == ()
    assert requires.fr_start(repo, BRANCH) is None


def test_record_refuses_a_value_that_is_no_full_commit_id_and_writes_nothing(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    a = _git(repo, "rev-parse", "HEAD")

    with pytest.raises(RequiresError, match="not a full commit id"):
        requires.record(repo, BRANCH, [Landing(a, "ok"), Landing(a[:12], "short")])
    with pytest.raises(RequiresError, match="not a full commit id"):
        requires.record(repo, BRANCH, [Landing(a, "ok")], start="HEAD")

    assert _values(repo) == []


def test_record_raises_on_a_git_failure(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()

    with pytest.raises(RequiresError, match="could not"):
        requires.record(plain, BRANCH, [Landing("a" * 40, "batch-1")])


def test_record_refuses_an_invalid_branch_name_and_writes_nothing(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    a = _git(repo, "rev-parse", "HEAD")

    with pytest.raises(RequiresError, match="not a valid branch name"):
        requires.record(repo, "bad..n", [Landing(a, "batch-1")])

    assert _values(repo, "bad..n") == []


# ---------- a repository git will not read is never "no record" (p1-r1) ----------


def test_required_raises_outside_a_repository(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()

    with pytest.raises(RequiresError, match="could not read"):
        requires.required(plain, BRANCH)


def test_required_raises_when_git_refuses_the_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    requires.record(repo, BRANCH, [Landing(_git(repo, "rev-parse", "HEAD"), "batch-1")])
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")  # dubious ownership

    with pytest.raises(RequiresError, match="could not read"):
        requires.required(repo, BRANCH)
    with pytest.raises(RequiresError, match="could not"):
        requires.check_checkout(repo, BRANCH, repo)


def test_required_raises_on_an_empty_value(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _git(repo, "config", "--add", f"branch.{BRANCH}.fr-requires", "")

    with pytest.raises(RequiresError, match="not a full commit id"):
        requires.required(repo, BRANCH)


# ---------- required ----------


def test_required_is_empty_without_a_record(tmp_path: Path) -> None:
    assert requires.required(_repo(tmp_path), BRANCH) == ()


def test_required_raises_on_a_value_that_is_no_full_commit_id(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _git(repo, "config", "--add", f"branch.{BRANCH}.fr-requires", "abc123 batch-1")

    with pytest.raises(RequiresError, match="abc123"):
        requires.required(repo, BRANCH)


def test_required_raises_when_git_cannot_read_the_configuration(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    with (repo / ".git" / "config").open("a") as fh:
        fh.write("[branch\n")

    with pytest.raises(RequiresError, match="could not read"):
        requires.required(repo, BRANCH)


# ---------- start_of ----------


def test_start_of_answers_workspace_then_local_then_origin_then_none(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    local = _git(repo, "rev-parse", "HEAD")
    _git(repo, "branch", BRANCH)
    ahead = _commit(repo, "ahead")
    wt = tmp_path / "wt"
    _git(repo, "worktree", "add", "-q", "--detach", str(wt), ahead)
    save_state(carried_state(repo, BRANCH, wt, "host", "worktree"))

    assert requires.start_of(repo, BRANCH) == requires.Start(ahead, "workspace", str(wt))

    _git(repo, "worktree", "remove", "--force", str(wt))
    assert requires.start_of(repo, BRANCH) == requires.Start(local, "local", BRANCH)

    _git(repo, "branch", "-q", "-D", BRANCH)
    _git(repo, "update-ref", f"refs/remotes/origin/{BRANCH}", ahead)
    assert requires.start_of(repo, BRANCH) == requires.Start(ahead, "remote", f"origin/{BRANCH}")

    _git(repo, "update-ref", "-d", f"refs/remotes/origin/{BRANCH}")
    assert requires.start_of(repo, BRANCH) is None


def test_start_of_raises_when_the_workspace_cannot_be_read(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _git(repo, "branch", BRANCH)
    wt = tmp_path / "not-a-checkout"
    wt.mkdir()
    save_state(carried_state(repo, BRANCH, wt, "host", "worktree"))

    with pytest.raises(RequiresError, match=str(wt)):
        requires.start_of(repo, BRANCH)


# ---------- missing ----------


def test_missing_tells_absent_not_contained_and_gits_words_apart(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "-b", "side")
    side = _commit(repo, "side")
    _git(repo, "checkout", "-q", "main")
    head = _commit(repo, "main2")
    tree = _git(repo, "rev-parse", "HEAD^{tree}")
    gone = "0123456789abcdef" * 2 + "01234567"
    landings = [
        Landing(base, "contained"),
        Landing(side, "elsewhere"),
        Landing(gone, "nowhere"),
        Landing(tree, "a-tree"),
    ]

    found = requires.missing(repo, head, landings)

    assert [(m.landing.label, m.shallow) for m in found] == [
        ("elsewhere", False),
        ("nowhere", False),
        ("a-tree", False),
    ]
    assert found[0].why == "not contained"
    assert found[1].why == "absent"
    assert "not a commit" in found[2].why or "Not a valid commit" in found[2].why
    assert requires.missing(repo, head, [Landing(base, "contained")]) == ()


def test_missing_says_when_the_clone_is_shallow(tmp_path: Path) -> None:
    origin = _repo(tmp_path, "origin")
    old = _git(origin, "rev-parse", "HEAD")
    _commit(origin, "new")
    shallow = tmp_path / "shallow"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", f"file://{origin}", str(shallow)], check=True
    )
    head = _git(shallow, "rev-parse", "HEAD")

    (found,) = requires.missing(shallow, head, [Landing(old, "batch-1")])

    assert found.shallow is True
    assert found.why == "absent"


def test_only_exit_0_of_the_ancestry_check_is_a_yes(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    a = _git(repo, "rev-parse", "HEAD")

    def run(argv: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        if argv[:2] == ["git", "merge-base"]:
            return subprocess.CompletedProcess(argv, 2, stdout="", stderr="fatal: odd failure\n")
        return subprocess_runner(argv, **kw)

    (found,) = requires.missing(repo, a, [Landing(a, "batch-1")], run=run)

    assert found.why == "git merge-base exited 2: fatal: odd failure"
