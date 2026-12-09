"""The migration gate leaves the epic root alone; `fr migrate artifacts --yes` commits it
through `commit_epic` (spec 2026-12-09-epics-off-repo R14; plan phase 1, task 6).

The `epic` kind is still at version 1, so a throwaway 1 -> 2 migration is registered in a
local `MigrationRegistry` (as tests/unit/test_migration_runner.py does) and the epic below
the epic root carries the stale stamp 1. Real quiet fixture; git is never mocked."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.registry import ARTIFACT_KINDS, own_feature
from fr.artifacts.runner import MigrationRegistry, SchemaMigration, is_stale, plan_migrations
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.epic_helpers import EPIC
from tests.unit.epic_root_repos import Placed, commit_placement, placed, placement_worktree
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

MARK = "<!-- migrated -->\n"


def _registry() -> MigrationRegistry:
    kind = replace(ARTIFACT_KINDS["epic"], current_version=2)
    reg = MigrationRegistry(kinds={kind.name: kind})

    def fn(path: Path) -> None:
        path.write_text(path.read_text() + MARK)

    reg.register(SchemaMigration("epic", 1, 2, fn))
    return reg


def _stale_epic(fixture: Placed) -> Path:
    epic = paths.epic_write_root(fixture.root) / paths.KIND_DIRS["epic"] / "demo.md"
    commit_placement(fixture, {epic: EPIC}, "a stale epic")
    return epic


@pytest.mark.parametrize("kind", [paths.QUIET, paths.STEALTH])
def test_the_gate_neither_owns_nor_migrates_the_epic_root(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    epic = _stale_epic(fixture)
    reg = _registry()
    assert own_feature(fixture.root)(epic) is False
    assert is_stale(fixture.root, registry=reg) is False
    assert not [a for a in plan_migrations(fixture.root, registry=reg) if a.path == epic]


@pytest.mark.parametrize("kind", [paths.QUIET, paths.STEALTH])
def test_migrate_artifacts_lands_the_epic_root_in_one_pushed_commit(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.artifacts.runner as runner

    fixture = placed(kind, tmp_path)
    epic = _stale_epic(fixture)
    monkeypatch.setattr(runner, "MIGRATIONS", _registry())
    monkeypatch.chdir(fixture.root)
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root)}
    preview = CliRunner().invoke(app, ["migrate", "artifacts"], env=env)
    assert preview.exit_code == 0, preview.output
    assert "epic root" in preview.output and "demo.md" in preview.output
    assert MARK not in epic.read_text()
    result = CliRunner().invoke(app, ["migrate", "artifacts", "--yes"], env=env)
    assert result.exit_code == 0, result.output
    rel = fixture.rel(f"{paths.KIND_DIRS['epic']}/demo.md")
    text = fixture.show(rel)
    assert text.endswith(MARK) and "fr_schema: 2" in text
    changed = git(fixture.remote, "show", "--name-only", "--format=", fixture.branch).split()
    assert changed == [rel]
    assert git(placement_worktree(fixture), "status", "--porcelain").strip() == ""
    assert "another feature's" not in result.output


def test_migrate_yes_refuses_the_epic_root_from_a_detached_quiet_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r4: under quiet a detached HEAD reads a snapshot of the `fr` branch, which no
    writer writes; `--yes` refuses, naming the cause, instead of migrating nothing. (Under
    stealth a detached checkout still reads the tracking clone, so it migrates as usual.)"""
    import fr.artifacts.runner as runner

    fixture = placed(paths.QUIET, tmp_path)
    _stale_epic(fixture)
    monkeypatch.setattr(runner, "MIGRATIONS", _registry())
    git(fixture.root, "checkout", "-q", "--detach")
    monkeypatch.chdir(fixture.root)
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root)}
    before = fixture.tip()
    result = CliRunner().invoke(app, ["migrate", "artifacts", "--yes"], env=env)
    assert result.exit_code == 2, result.output
    assert "detached" in result.output
    assert fixture.tip() == before


@pytest.mark.parametrize("kind", [paths.QUIET, paths.STEALTH])
def test_migrate_artifacts_renames_the_epic_roots_old_artifact_root(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p2-r7: an epic written before the root moved sits at
    `epics/<old root>/epics/<slug>.md`. `fr migrate artifacts --yes` renames it through the
    epic root's own writer, as path moves that change no byte, in one pushed commit."""
    fixture = placed(kind, tmp_path)
    top = paths.epic_write_root(fixture.root)
    epic_rel, journal_rel = paths.KIND_DIRS["epic"], paths.KIND_DIRS["journal-epics"]
    old_epic, old_journal = paths.to_old_root(epic_rel), paths.to_old_root(journal_rel)
    assert old_epic is not None and old_journal is not None
    journal = "# demo\n"
    commit_placement(
        fixture,
        {top / old_epic / "demo.md": EPIC, top / old_journal / "demo.md": journal},
        "epics written before the root moved",
    )
    monkeypatch.chdir(fixture.root)
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root)}
    preview = CliRunner().invoke(app, ["migrate", "artifacts"], env=env)
    assert preview.exit_code == 0, preview.output
    assert "epic root" in preview.output and "2 file(s)" in preview.output
    assert (top / old_epic / "demo.md").is_file()
    result = CliRunner().invoke(app, ["migrate", "artifacts", "--yes"], env=env)
    assert result.exit_code == 0, result.output
    files = fixture.files()
    assert fixture.rel(f"{epic_rel}/demo.md") in files, files
    assert fixture.rel(f"{old_epic}/demo.md") not in files, files
    assert fixture.show(fixture.rel(f"{epic_rel}/demo.md")) == EPIC
    assert fixture.rel(f"{journal_rel}/demo.md") in files, files
    assert fixture.rel(f"{old_journal}/demo.md") not in files, files
    assert git(placement_worktree(fixture), "status", "--porcelain").strip() == ""
