"""The migration gate leaves the epic root alone; `fr migrate artifacts --yes` commits it
through `commit_epic` (spec 2026-12-09-epics-off-repo R14; plan phase 1, task 6).

The `epic` kind is still at version 1, so a throwaway 1 -> 2 migration is registered in a
local `MigrationRegistry` (as tests/unit/test_migration_runner.py does) and the epic below
the epic root carries the stale stamp 1. Real quiet fixture; git is never mocked."""

from __future__ import annotations

import fcntl
import os
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.registry import ARTIFACT_KINDS, own_feature
from fr.artifacts.runner import MigrationRegistry, SchemaMigration, is_stale, plan_migrations
from fr.cli import app
from fr.placement import quiet, stealth
from typer.testing import CliRunner

from tests.unit.epic_helpers import EPIC
from tests.unit.epic_root_repos import (
    EPIC_REL,
    Placed,
    commit_placement,
    placed,
    placement_worktree,
    push_from,
    second_clone,
    shared_work,
    unpublished_commit,
)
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
    epic = paths.epic_write_root(fixture.root) / EPIC_REL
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
    assert "epic root" in preview.output and EPIC_REL in preview.output
    assert MARK not in epic.read_text()
    result = CliRunner().invoke(app, ["migrate", "artifacts", "--yes"], env=env)
    assert result.exit_code == 0, result.output
    rel = fixture.rel(EPIC_REL)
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
def test_the_epic_root_is_migrated_beside_another_sessions_unpublished_work(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 2026-12-batch-epic-write-isolation R1, R3, R11: the report names the file as the
    branch does, for the shared worktree does not hold the version it wrote."""
    import fr.artifacts.runner as runner

    fixture = placed(kind, tmp_path)
    _stale_epic(fixture)
    work = shared_work(fixture)
    before = work.state()
    monkeypatch.setattr(runner, "MIGRATIONS", _registry())
    monkeypatch.chdir(fixture.root)
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root)}
    result = CliRunner().invoke(app, ["migrate", "artifacts", "--yes"], env=env)
    assert result.exit_code == 0, result.output
    assert f"migrated (epic root): epics/{EPIC_REL} ·" in result.output
    assert fixture.show(fixture.rel(EPIC_REL)).endswith(MARK)
    assert work.state() == before


# --- a stealth clone that is there already (review p1-r1) --------------------------------------


def _spec_text(version: int) -> str:
    return f"---\nfr_schema: {version}\n---\n# Mine\n\n## Implementation Plans\n"


def _with_spec_step() -> MigrationRegistry:
    """`_registry`, and a next version of the spec kind too."""
    now = ARTIFACT_KINDS["spec"].current_version
    spec = replace(ARTIFACT_KINDS["spec"], current_version=now + 1)
    epic = replace(ARTIFACT_KINDS["epic"], current_version=2)
    reg = MigrationRegistry(kinds={"epic": epic, "spec": spec})

    def mark(path: Path) -> None:
        path.write_text(path.read_text() + MARK)

    reg.register(SchemaMigration("epic", 1, 2, mark))
    reg.register(SchemaMigration("spec", now, now + 1, mark))
    return reg


def _behind_a_migrated_spec(tmp_path: Path) -> tuple[Placed, Path]:
    """This branch's spec is stale in the clone, and another host has migrated and pushed it;
    a stale epic is published too."""
    from fr.artifacts.layout import layout_for

    fixture = placed(paths.STEALTH, tmp_path)
    now = ARTIFACT_KINDS["spec"].current_version
    layout = layout_for(fixture.root)
    spec = layout.place(layout.start()) / "spec.md"
    epic = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {spec: _spec_text(now), epic: EPIC})
    rel = spec.relative_to(paths.epic_write_root(fixture.root).parent).as_posix()
    other = second_clone(fixture, tmp_path)
    push_from(other, fixture, {f"../{rel}": _spec_text(now + 1) + MARK})
    return fixture, spec


def _migrate(fixture: Placed, monkeypatch: pytest.MonkeyPatch):
    import fr.artifacts.runner as runner

    monkeypatch.setattr(runner, "MIGRATIONS", _with_spec_step())
    monkeypatch.chdir(fixture.root)
    stealth.reset_caches()  # as a process of its own: the clone is synced once in each
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root)}
    return CliRunner().invoke(app, ["migrate", "artifacts", "--yes"], env=env)


def test_a_stealth_clone_is_synced_before_its_own_artifacts_are_migrated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, spec = _behind_a_migrated_spec(tmp_path)
    result = _migrate(fixture, monkeypatch)
    assert result.exit_code == 0, result.output
    clone = placement_worktree(fixture)
    assert spec.read_text().count(MARK) == 1, "what another host migrated is not migrated again"
    assert git(clone, "status", "--porcelain").strip() == ""
    assert fixture.show(fixture.rel(EPIC_REL)).endswith(MARK)
    stealth.reset_caches()
    paths.space_for(fixture.root)  # and the next writer of the host is not blocked


@pytest.mark.parametrize("why", ["busy", "conflict", "rebasing"])
def test_a_stealth_clone_that_cannot_be_synced_holds_back_only_the_feature(
    why: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, spec = _behind_a_migrated_spec(tmp_path)
    clone = placement_worktree(fixture)
    git_dir = Path(git(clone, "rev-parse", "--absolute-git-dir").strip())
    monkeypatch.setattr(quiet, "LOCK_WAIT_SECONDS", 0.2)
    if why != "busy":
        unpublished_commit(fixture, {spec: spec.read_text() + "mine\n"})
    if why == "rebasing":
        git(clone, "fetch", "-q", "origin")
        with pytest.raises(subprocess.CalledProcessError):
            git(clone, "rebase", f"origin/{fixture.branch}")
    before = spec.read_text(), git(clone, "rev-parse", "HEAD"), git(clone, "status", "--porcelain")
    with (git_dir / quiet.LOCK_NAME).open("a") as lock:
        if why == "busy":
            fcntl.flock(lock, fcntl.LOCK_EX)
        result = _migrate(fixture, monkeypatch)
    assert result.exit_code == 2, result.output
    assert "this feature's artifacts are not migrated" in " ".join(result.output.split())
    assert "migrated (epic root): epics/demo/epic.md" in result.output
    assert fixture.show(fixture.rel(EPIC_REL)).endswith(MARK)
    after = spec.read_text(), git(clone, "rev-parse", "HEAD"), git(clone, "status", "--porcelain")
    assert after == before
