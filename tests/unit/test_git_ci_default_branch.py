"""`remote_default_ref` takes the default branch the CI itself names (spec R3-R7)."""

from __future__ import annotations

import ast
import json
import subprocess
from pathlib import Path

import fr.git as fr_git
import pytest
from fr import git_cache
from fr.git import remote_default_ref

_ENV = (
    "CI",
    "GITHUB_ACTIONS",
    "GITLAB_CI",
    "CI_DEFAULT_BRANCH",
    "CI_PROJECT_DIR",
    "GITHUB_EVENT_PATH",
    "GITHUB_WORKSPACE",
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=a@example.org", "-c", "user.name=a", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def _clone(tmp_path: Path, name: str, remote: Path) -> Path:
    clone = tmp_path / name
    subprocess.run(["git", "clone", "-q", str(remote), str(clone)], check=True, capture_output=True)
    _git(clone, "remote", "set-head", "origin", "-d")
    return clone


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    for name in _ENV:
        monkeypatch.delenv(name, raising=False)
    seed = tmp_path / "seed"
    seed.mkdir()
    _git(seed, "init", "-q", "-b", "main")
    (seed / "f").write_text("x")
    _git(seed, "add", "f")
    _git(seed, "commit", "-qm", "init")
    _git(seed, "branch", "dev")
    bare = tmp_path / "remote.git"
    subprocess.run(
        ["git", "clone", "-q", "--bare", str(seed), str(bare)], check=True, capture_output=True
    )
    return _clone(tmp_path, "clone", bare), bare


def _ci(monkeypatch: pytest.MonkeyPatch, clone: Path, branch: str = "dev") -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("CI_DEFAULT_BRANCH", branch)
    monkeypatch.setenv("CI_PROJECT_DIR", str(clone))


def test_ci_default_branch_names_the_ref(world, monkeypatch) -> None:
    clone, _ = world
    _ci(monkeypatch, clone)
    assert remote_default_ref(clone) == "origin/dev"


def test_the_event_pair_names_the_ref(world, monkeypatch, tmp_path) -> None:
    clone, _ = world
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"repository": {"default_branch": "dev"}}))
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_WORKSPACE", str(clone))
    assert remote_default_ref(clone) == "origin/dev"


def test_an_empty_name_falls_through_to_the_event_pair(world, monkeypatch, tmp_path) -> None:
    clone, _ = world
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"repository": {"default_branch": "dev"}}))
    _ci(monkeypatch, clone, branch="")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_WORKSPACE", str(clone))
    assert remote_default_ref(clone) == "origin/dev"


def test_origin_head_still_wins(world, monkeypatch) -> None:
    clone, _ = world
    _git(clone, "remote", "set-head", "origin", "main")
    _ci(monkeypatch, clone)
    assert remote_default_ref(clone) == "origin/main"


def test_a_name_with_no_remote_branch_is_ignored(world, monkeypatch) -> None:
    clone, _ = world
    _ci(monkeypatch, clone, branch="nope")
    assert remote_default_ref(clone) == "origin/main"


def test_a_clone_outside_the_ci_directory_is_ignored(world, monkeypatch, tmp_path) -> None:
    clone, bare = world
    other = _clone(tmp_path, "other", bare)
    _ci(monkeypatch, clone)
    assert remote_default_ref(other) == "origin/main"


@pytest.mark.parametrize("name", ["@{-1}", "-x", "a..b"])
def test_a_bad_name_is_ignored(world, monkeypatch, name) -> None:
    clone, _ = world
    _ci(monkeypatch, clone, branch=name)
    assert remote_default_ref(clone) == "origin/main"


@pytest.mark.parametrize(
    "body", ["{not json", None, json.dumps({"repository": {"default_branch": 7}})]
)
def test_a_bad_event_file_is_ignored(world, monkeypatch, tmp_path, body) -> None:
    clone, _ = world
    event = tmp_path / "event.json"
    if body is not None:
        event.write_text(body)
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_WORKSPACE", str(clone))
    assert remote_default_ref(clone) == "origin/main"


def test_outside_ci_the_names_are_ignored(world, monkeypatch, tmp_path) -> None:
    clone, _ = world
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"repository": {"default_branch": "dev"}}))
    monkeypatch.setenv("CI_DEFAULT_BRANCH", "dev")
    monkeypatch.setenv("CI_PROJECT_DIR", str(clone))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_WORKSPACE", str(clone))
    assert remote_default_ref(clone) == "origin/main"


def test_a_remote_with_only_the_ci_branch_resolves(tmp_path, monkeypatch) -> None:
    for name in _ENV:
        monkeypatch.delenv(name, raising=False)
    seed = tmp_path / "seed"
    seed.mkdir()
    _git(seed, "init", "-q", "-b", "dev")
    (seed / "f").write_text("x")
    _git(seed, "add", "f")
    _git(seed, "commit", "-qm", "init")
    clone = _clone(tmp_path, "clone", seed)
    assert remote_default_ref(clone) is None
    _ci(monkeypatch, clone)
    assert remote_default_ref(clone) == "origin/dev"


def test_the_cached_answer_is_not_reused_after_the_ref_goes(world, monkeypatch) -> None:
    clone, _ = world
    _ci(monkeypatch, clone)
    with git_cache.scope():
        assert remote_default_ref(clone) == "origin/dev"
        _git(clone, "update-ref", "-d", "refs/remotes/origin/dev")
        assert remote_default_ref(clone) == "origin/main"


def test_fr_git_does_not_import_fr_artifacts() -> None:
    tree = ast.parse(Path(fr_git.__file__).read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        assert not [n for n in names if n.startswith("fr.artifacts")], names
