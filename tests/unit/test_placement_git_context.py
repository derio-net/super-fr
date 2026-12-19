"""A hook's repository is not the checkout a placement read asks about (#2118, #2117)."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from fr.archive import paths_dirty
from fr.artifacts.view import _git as view_git
from fr.commands.common import resolve_repo_root
from fr.git import git_answer, repo_root
from fr.git_policy.push import run_git
from fr.isolation.runner import subprocess_runner
from fr.isolation.types import IsolationState, save_state
from fr.placement import move, quiet
from fr.placement.move_git import MoveError, _commit_tree
from fr.triage.gitseam import git as checkout_git

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import ROW, _home, _row
from tests.unit.settings_repo import git, make_repo

__all__ = ["_home", "clean_quiet"]


def _index(root: Path) -> Path:
    return Path(git(root, "rev-parse", "--absolute-git-dir").strip()) / "index"


def _stamp(index: Path) -> tuple[bytes, int]:
    return index.read_bytes(), index.stat().st_mtime_ns


@pytest.mark.parametrize("mode", ["git-dir", "work-tree", "index-only"])
def test_linked_pre_commit_reads_quiet_like_the_shell(
    clean_quiet: CleanProduct, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    product = clean_quiet
    product.feature("a", rows=[_row(ROW)])
    product.merge("a")
    ws = tmp_path / "linked"
    git(product.root, "worktree", "add", "-qb", "fix/hook", str(ws), "main")
    config = quiet.ensure_config_worktree(ws)
    assert config is not None
    (ws / ".fr").mkdir(exist_ok=True)
    (ws / ".fr/settings.yaml").write_text("not: the configuration branch\n")
    for key in ("FR_SKIP_MIGRATION", "FR_REPO_ROOT"):
        monkeypatch.delenv(key, raising=False)
    cmd = [sys.executable, "-P", "-m", "fr", "acceptance", "check", "--no-fetch"]
    shell = subprocess.run(cmd, cwd=ws, capture_output=True, text=True)
    assert shell.returncode == 0 and ROW in shell.stdout, shell.stdout + shell.stderr

    # Leave unrelated staging in the real index; commit only through a private one.
    (ws / "later").write_text("staged\n")
    git(ws, "add", "later")
    index = _index(ws)
    before = _stamp(index)
    private = tmp_path / "caller-index"
    monkeypatch.setenv("GIT_INDEX_FILE", str(private))
    monkeypatch.setenv("GIT_DIR", str(index.parent))
    git(ws, "read-tree", "HEAD")
    (ws / "now").write_text("commit this\n")
    git(ws, "add", "now")
    assert quiet.require_current_config_worktree(ws) == config
    assert quiet.fr_worktree_problem(product.wt) is None
    hook = product.root / ".git/hooks/pre-commit"
    output = tmp_path / "answer"
    hook.write_text(
        "#!/bin/sh\nset -eu\n"
        'test -n "$GIT_DIR" && test -n "$GIT_INDEX_FILE" || exit 99\n'
        + ("unset GIT_DIR GIT_WORK_TREE\n" if mode == "index-only" else "")
        + ('export GIT_WORK_TREE="$PWD"\n' if mode == "work-tree" else "")
        + f"{shlex.join(cmd)} > {shlex.quote(str(output))}\n"
    )
    hook.chmod(0o755)
    commit = subprocess.run(
        ["git", "commit", "-qm", "hook"], cwd=ws, capture_output=True, text=True
    )
    assert commit.returncode == 0, commit.stderr
    assert output.read_text() == shell.stdout
    assert git(ws, "show", "--format=", "--name-only", "HEAD").strip() == "now"
    assert _stamp(index) == before


def test_explicit_checkout_and_private_index_win(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    other = tmp_path / "other"
    git(root, "worktree", "add", "-qb", "other", str(other))
    (other / "sub").mkdir()
    (tmp_path / "caller").mkdir()
    caller = make_repo(tmp_path / "caller")
    (caller / "pending").write_text("pending\n")
    git(caller, "add", "pending")
    before = {i: _stamp(i) for i in (_index(caller), _index(other))}
    with monkeypatch.context() as hook:
        for key, path in {
            "GIT_DIR": caller / ".git",
            "GIT_WORK_TREE": caller,
            "GIT_COMMON_DIR": caller / ".git",
            "GIT_INDEX_FILE": _index(caller),
            "GIT_OBJECT_DIRECTORY": caller / ".git/objects",
        }.items():
            hook.setenv(key, str(path))
        hook.setenv("GIT_AUTHOR_NAME", "fixture")
        assert resolve_repo_root(other / "sub") == repo_root(other) == other.resolve()
        assert git_answer(other, "branch", "--show-current").stdout.strip() == "other"
        assert view_git(other, ["ls-files"]) == b"README.md\n"
        made = _commit_tree(other, None, [], {"only": ("100644", b"own")}, "private", None)
        objects = tmp_path / "private-objects"
        objects.mkdir()
        blob = (
            view_git(
                other,
                ["hash-object", "-w", "--stdin"],
                b"private blob",
                env={"GIT_OBJECT_DIRECTORY": str(objects)},
            )
            .decode()
            .strip()
        )
        assert (objects / blob[:2] / blob[2:]).is_file()
        assert os.environ["GIT_WORK_TREE"] == str(caller)
    assert git(other, "ls-tree", "--name-only", made).strip() == "only"
    assert git(other, "show", "-s", "--format=%an", made).strip() == "fixture"
    assert {i: _stamp(i) for i in before} == before


def _sibling(root: Path, branch: str) -> Path:
    ws = root.parent / branch
    git(root, "worktree", "add", "-qb", branch, str(ws))
    save_state(
        IsolationState(
            repo_root=root,
            branch=branch,
            worktree=ws,
            profile="worktree",
            created_at="2026-01-01T00:00:00Z",
        )
    )
    return ws


def test_move_reports_only_changed_siblings_without_refreshing_any_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    siblings = [_sibling(root, name) for name in ("clean", "staged", "dirty")]
    for ws in siblings[1:]:
        (ws / "edit").write_text("original\n")
        git(ws, "add", "edit")
        git(ws, "commit", "-qm", "tracked")
        (ws / "edit").write_text("changed\n")
    git(siblings[1], "add", "edit")
    for ws in siblings:
        # Same bytes, stale stat cache: an ordinary status would refresh it.
        os.utime(ws / "README.md", (1000000000, 1000000000))
    before = {i: _stamp(i) for i in map(_index, siblings)}
    monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
    assert sorted(move.dirty_workspaces(root)) == sorted(
        f"{w} ({w.name}): edit" for w in siblings[1:]
    )
    assert {i: _stamp(i) for i in before} == before
    monkeypatch.setenv("GIT_DIR", str(root / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(root))
    monkeypatch.setenv("GIT_INDEX_FILE", str(root / ".git/index"))
    assert sorted(move.dirty_workspaces(root)) == sorted(
        f"{w} ({w.name}): edit" for w in siblings[1:]
    )
    assert {i: _stamp(i) for i in before} == before


def test_foreign_probes_see_sibling_staging_and_respect_its_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    ws = _sibling(root, "foreign")
    (ws / "pending").write_text("staged")
    git(ws, "add", "pending")
    os.utime(ws / "README.md", (1000000000, 1000000000))
    index = _index(ws)
    before = _stamp(index)
    monkeypatch.setenv("GIT_DIR", str(root / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(root / ".git/index"))
    monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
    args = ["status", "--porcelain"]
    assert paths_dirty(root, ws / "pending")
    assert run_git(ws, args).stdout == "A  pending\n"
    assert checkout_git(args, ws) == "A  pending\n"
    assert subprocess_runner(["git", *args], cwd=ws).stdout == "A  pending\n"
    assert _stamp(index) == before
    lock = index.with_suffix(".lock")
    lock.write_bytes(b"held")
    (ws / "pending").write_text("changed")
    assert run_git(ws, ["add", "pending"]).returncode != 0
    assert lock.read_bytes() == b"held" and _stamp(index) == before
    lock.unlink()
    assert run_git(ws, ["add", "pending"]).returncode == 0
    assert git_answer(ws, "show", ":pending").stdout == "changed"


def test_failed_sibling_status_is_not_clean(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    sibling = _sibling(root, "unreadable")
    _index(sibling).write_bytes(b"corrupt")
    with pytest.raises(MoveError, match="status"):
        move.dirty_workspaces(root)
