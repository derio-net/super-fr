"""The session whose unpublished work an epic write landed beside publishes it afterwards with
its ordinary command (spec 2026-12-batch-epic-write-isolation R4, R10). Real quiet and stealth
fixtures; git is never mocked."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.commit import commit_paths
from fr.artifacts.layout import layout_for
from fr.cli import app
from fr.epic.root import commit_epic
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement import stealth
from typer.testing import CliRunner

from tests.unit.epic_root_repos import (
    EPIC_REL,
    OTHERS,
    Placed,
    commit_placement,
    placed,
    placement_worktree,
    unpublished_commit,
)
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home
from tests.unit.test_solo_publication import advance, reject, workspace

__all__ = ["stealth_home"]

NOTE = "notes/a.md"


def _epic_write(root: Path) -> str | None:
    def build(epic_root: Path) -> list[Path]:
        target = epic_root / NOTE
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("decided\n")
        return [target]

    return commit_epic(root, build, "chore(epic): a note", retry=True)


def _fr(root: Path, monkeypatch: pytest.MonkeyPatch, *argv: str) -> object:
    monkeypatch.chdir(root)
    return CliRunner().invoke(app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(root)})


def _owner(fixture: Placed) -> tuple[Path, Path]:
    """Session A: its workspace, and a file its feature has committed and not published."""
    root = HostWorktreeTarget(fixture.root).up(profile=None, branch="feat/owner").worktree
    layout = layout_for(root)
    mine = layout.place(layout.start()) / "evidence/mine.md"
    mine.parent.mkdir(parents=True, exist_ok=True)
    mine.write_text("mine\n")
    assert commit_paths(root, [mine], "chore(fr): mine").committed
    return root, mine


def test_the_owners_push_lands_both_beside_an_uncommitted_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    third = paths.space_for(fixture.root).root / OTHERS / "evidence/third.md"
    commit_placement(fixture, {third: "published\n"})
    owner, mine = _owner(fixture)
    third.write_text("a third session is writing this\n")
    epic = _epic_write(fixture.root)
    result = _fr(owner, monkeypatch, "push")
    assert result.exit_code == 0, result.output
    shared = placement_worktree(fixture)
    assert fixture.show(mine.relative_to(shared).as_posix()) == "mine\n"
    assert fixture.show(fixture.rel(NOTE)) == "decided\n"
    assert git(fixture.remote, "merge-base", "--is-ancestor", str(epic), "fr") == ""
    assert third.read_text() == "a third session is writing this\n"
    assert git(shared, "rev-parse", "HEAD").strip() == fixture.tip()


def test_the_owners_push_refuses_a_file_that_the_new_tip_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Somebody has begun the same epic in the shared worktree since the write landed."""
    fixture = placed(paths.QUIET, tmp_path)
    paths.space_for(fixture.root)
    owner, _ = _owner(fixture)
    _epic_write(fixture.root)
    begun = paths.epic_write_root(fixture.root) / NOTE
    begun.parent.mkdir(parents=True)
    begun.write_text("begun by hand\n")
    shared, tip = placement_worktree(fixture), fixture.tip()
    head = git(shared, "rev-parse", "HEAD")
    result = _fr(owner, monkeypatch, "push")
    assert result.exit_code == 2, result.output
    assert f"epics/{NOTE}" in " ".join(result.output.split())
    assert begun.read_text() == "begun by hand\n"
    assert git(shared, "rev-parse", "HEAD") == head and fixture.tip() == tip


def test_a_runs_boundary_is_published_by_its_run(tmp_path: Path) -> None:
    owner, run = workspace(tmp_path, "quiet")
    bare = tmp_path / "origin.git"
    hook = reject(bare)
    assert advance(run).exit_code == 2
    hook.unlink()
    shared = paths.space_for(owner).checkout
    boundary = git(shared, "log", "-1", "--format=%s", "HEAD")
    other = HostWorktreeTarget(tmp_path / "work").up(profile=None, branch="feat/other").worktree
    epic = _epic_write(other)
    assert git(shared, "log", "-1", "--format=%s", "HEAD") == boundary
    resumed = advance(run)
    assert resumed.exit_code == 0, (resumed.exception, resumed.output)
    assert git(bare, "show", f"fr:epics/{NOTE}") == "decided\n"
    assert git(bare, "merge-base", "--is-ancestor", str(epic), "fr") == ""
    assert boundary in git(bare, "log", "--format=%s", "fr")


def test_under_stealth_the_next_recorded_step_publishes_both(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The epic and epic-journal commands themselves neither replay nor push the clone's
    commits, in the state that every epic write beside them leaves."""
    fixture = placed(paths.STEALTH, tmp_path)
    layout = layout_for(fixture.root)
    mine = layout.place(layout.start()) / "evidence/mine.md"
    commit = unpublished_commit(fixture, {mine: "mine\n"})
    clone = placement_worktree(fixture)
    for argv in (
        ("epic", "create", "demo"),
        ("journal", "add", "--scope", "epic", "--slug", "demo", "--kind", "finding",
         "--id", "f1", "--title", "t", "--state", "open", "--review-scope", "in"),
        ("journal", "resolve", "--scope", "epic", "--slug", "demo", "--id", "f1",
         "--state", "fixed", "--note", "done"),
        ("journal", "render", "--scope", "epic", "--slug", "demo"),
        ("journal", "check", "--scope", "epic", "--slug", "demo"),
        ("epic", "check", "demo", "--offline"),
        ("epic", "status", "demo", "--offline"),
        ("epic", "edit", "demo"),
        ("epic", "save", "demo"),
        ("epic", "close", "demo", "--offline"),
        ("epic", "close", "demo", "--offline", "--yes"),
    ):  # fmt: skip
        stealth.reset_caches()  # as a process of its own: the clone is synced once in each
        result = _fr(fixture.root, monkeypatch, *argv)
        assert result.exit_code == (2 if argv[1] == "close" else 0), (argv, result.output)
        assert git(clone, "rev-parse", "HEAD").strip() == commit, argv
    named = fixture.rel(EPIC_REL)
    assert named in fixture.files()
    assert not any(f.endswith("evidence/mine.md") for f in fixture.files())

    stealth.reset_caches()
    layout = layout_for(fixture.root)
    step = layout.place(layout.start()) / "evidence/step.md"
    step.write_text("the next step\n")
    assert commit_paths(fixture.root, [step], "chore(fr): a step").committed
    landed = fixture.files()
    assert {"mine.md", "step.md"} <= {f.rpartition("/")[2] for f in landed} and named in landed
