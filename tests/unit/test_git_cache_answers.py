"""Inside one command, a read-only git question is asked of git once while nothing it read
changed (`fr.git_cache.answer`, #2354): a walk's `run resolve` asked `rev-parse --verify HEAD`,
`--show-toplevel` and the remote's refs over a hundred times each. A commit, a moved ref, a
new ref, a switched branch or a config edit in the middle of the command is seen by the next
question, and the answer is git's own."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fr import git_cache
from fr.git import git_answer
from fr.git_policy.push import run_git

_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **_ENV},
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    work = tmp_path / "work"
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _git(work, "commit", "-q", "--allow-empty", "-m", "one")
    _git(work, "push", "-q", "origin", "main")
    return work


@pytest.fixture
def spawned(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Every git process fr starts, by its argv after the safe.directory options: not this
    test's own (`git -C`), nor the system config's path, which fr asks once per process."""
    seen: list[list[str]] = []
    real = subprocess.run

    def run(argv: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(argv, list) and argv and argv[0] == "git" and argv[1:2] != ["-C"]:
            asked = [a for a in argv[1:] if not a.startswith("safe.directory") and a != "-c"]
            if asked[:2] != ["config", "--system"]:
                seen.append(asked)
        return real(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    return seen


def _asked(repo: Path, *args: str) -> str:
    done = git_answer(repo, *args)
    return f"{done.returncode}:{done.stdout}"


QUESTIONS: list[tuple[str, ...]] = [
    ("rev-parse", "--verify", "HEAD"),
    ("rev-parse", "--verify", "--quiet", "refs/remotes/origin/main^{commit}"),
    ("rev-parse", "--show-toplevel"),
    ("rev-parse", "--absolute-git-dir"),
    ("symbolic-ref", "--quiet", "HEAD"),
    ("remote", "get-url", "origin"),
    ("config", "init.defaultBranch"),
    ("for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/remotes"),
    ("log", "--format=%H %s"),
]


@pytest.mark.parametrize("question", QUESTIONS, ids=[" ".join(q) for q in QUESTIONS])
def test_a_question_asked_again_is_asked_of_git_once_and_answered_alike(
    repo: Path, spawned: list[list[str]], question: tuple[str, ...]
) -> None:
    uncached = _asked(repo, *question)
    spawned.clear()
    with git_cache.scope():
        answers = [_asked(repo, *question) for _ in range(3)]
    assert answers == [uncached] * 3
    assert [a for a in spawned if a[-len(question) :] == list(question)] == [list(question)]


def test_outside_a_scope_every_question_goes_to_git(repo: Path, spawned: list[list[str]]) -> None:
    for _ in range(3):
        _asked(repo, "rev-parse", "--verify", "HEAD")
    assert len(spawned) == 3


def test_an_object_id_is_answered_once(repo: Path, spawned: list[list[str]]) -> None:
    sha = _git(repo, "rev-parse", "HEAD")
    with git_cache.scope():
        for _ in range(3):
            _asked(repo, "ls-tree", "-r", "-z", "--full-tree", sha)
            _asked(repo, "cat-file", "-e", f"{sha}^{{commit}}")
            _asked(repo, "rev-list", "--parents", sha, "--")
    assert len(spawned) == 3


def _changes(repo: Path) -> dict[str, tuple[tuple[str, ...], Callable[[], None]]]:
    def commit() -> None:
        _git(repo, "commit", "-q", "--allow-empty", "-m", "two")

    def move_ref() -> None:
        _git(repo, "commit", "-q", "--allow-empty", "-m", "two")
        _git(repo, "update-ref", "refs/remotes/origin/main", _git(repo, "rev-parse", "HEAD"))

    def packed_move() -> None:
        _git(repo, "pack-refs", "--all")
        move_ref()

    def new_ref() -> None:
        _git(repo, "update-ref", "refs/remotes/origin/feat/x", _git(repo, "rev-parse", "HEAD"))

    def switch() -> None:
        _git(repo, "checkout", "-q", "-b", "feat/y")

    def config() -> None:
        _git(repo, "remote", "set-url", "origin", str(repo.parent / "elsewhere.git"))

    def default_branch() -> None:
        _git(repo, "config", "init.defaultBranch", "trunk")

    return {
        "a commit moves HEAD": (("rev-parse", "--verify", "HEAD"), commit),
        "a commit moves the log": (("log", "--format=%H %s"), commit),
        "a moved ref": (("rev-parse", "--verify", "--quiet", "refs/remotes/origin/main^{commit}"),
                        move_ref),
        "a ref moved after packing": (("rev-parse", "--verify", "--quiet",
                                       "refs/remotes/origin/main^{commit}"), packed_move),
        "a new nested ref": (("for-each-ref", "--format=%(refname)", "refs/remotes"), new_ref),
        "another branch": (("symbolic-ref", "--quiet", "HEAD"), switch),
        "HEAD on another branch": (("rev-parse", "--verify", "HEAD"), switch),
        "a changed url": (("remote", "get-url", "origin"), config),
        "a changed config key": (("config", "init.defaultBranch"), default_branch),
    }  # fmt: skip


@pytest.mark.parametrize(
    "change",
    [
        "a commit moves HEAD",
        "a commit moves the log",
        "a moved ref",
        "a ref moved after packing",
        "a new nested ref",
        "another branch",
        "HEAD on another branch",
        "a changed url",
        "a changed config key",
    ],
)
def test_a_change_in_the_middle_of_the_command_is_seen_by_the_next_question(
    repo: Path, change: str
) -> None:
    question, make = _changes(repo)[change]
    with git_cache.scope():
        before = _asked(repo, *question)
        assert _asked(repo, *question) == before
        if change == "HEAD on another branch":
            _git(repo, "commit", "-q", "--allow-empty", "-m", "on main")
            before = _asked(repo, *question)
            make()
            _git(repo, "commit", "-q", "--allow-empty", "-m", "on feat/y")
        else:
            make()
        after = _asked(repo, *question)
    assert after != before
    assert after == _asked(repo, *question)  # git's own answer, outside the scope


def test_pushs_runner_keeps_its_own_answers(repo: Path, spawned: list[list[str]]) -> None:
    with git_cache.scope():
        mine = [run_git(repo, ["rev-parse", "--absolute-git-dir"]).stdout for _ in range(2)]
        theirs = git_answer(repo, "rev-parse", "--absolute-git-dir").stdout
    assert mine[0] == mine[1] == theirs
    assert len(spawned) == 2  # one for each runner, and none again


def test_a_batch_of_object_ids_is_asked_once_and_a_question_in_another_directory_alike(
    repo: Path, spawned: list[list[str]]
) -> None:
    from fr.artifacts.view import _git as view_git

    sha = _git(repo, "rev-parse", "HEAD")
    with git_cache.scope():
        batches = [view_git(repo, ["cat-file", "--batch"], stdin=f"{sha}\n".encode()) for _ in "ab"]
        other = view_git(repo, ["cat-file", "--batch"], stdin=b"HEAD\n")
        again = view_git(repo, ["cat-file", "--batch"], stdin=b"HEAD\n")
        located = [git_answer(repo.parent, "-C", str(repo), "rev-parse", "--git-common-dir")
                   for _ in "ab"]  # fmt: skip
    assert batches[0] == batches[1] and other == again
    assert located[0].stdout == located[1].stdout
    assert len(spawned) == 1 + 2  # a name that is no object id goes to git each time
