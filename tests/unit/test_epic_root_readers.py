"""Every epic reader resolves the epic root (spec 2026-12-09-epics-off-repo R7; plan phase 1,
task 2), on real quiet and stealth fixtures with the epic committed on the placement
branch."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.acceptance.logical import resolve_logical_at
from fr.artifacts import paths
from fr.cli import app
from fr.epic.check import epic_files, locate_epic
from fr.journal.model import append_journal_entry, journal_path, resolve_journal_read_path
from typer.testing import CliRunner

from tests.unit.epic_helpers import EPIC, decision
from tests.unit.epic_root_repos import (
    FEATURE,
    FEATURE_YAML,
    JOURNAL_REL,
    Placed,
    placed,
    placement_worktree,
)
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

KINDS = [paths.QUIET, paths.STEALTH]


def seed_epic(fixture: Placed, slug: str = "demo", *, where: Path | None = None) -> Path:
    """The epic *slug* and its journal (`d1`, `d2`) below *where* (default: the epic root),
    committed on the placement branch and pushed. The epic file."""
    base = where if where is not None else paths.epic_write_root(fixture.root)
    epic = base / slug / "epic.md"
    epic.parent.mkdir(parents=True, exist_ok=True)
    epic.write_text(EPIC)
    journal = epic.with_name("journal.md")
    for entry in (decision("d1"), decision("d2")):
        append_journal_entry(journal, slug, entry)
    wt = placement_worktree(fixture)
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", f"seed {slug}")
    git(wt, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    git(wt, "fetch", "-q", "origin")
    return epic


@pytest.mark.parametrize("kind", KINDS)
def test_epic_files_and_locate_find_the_epic_root(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    epic = seed_epic(fixture)
    assert epic_files(fixture.root, "demo") == [(epic, False)]
    assert locate_epic(fixture.root, "demo") == (epic, False)


@pytest.mark.parametrize("kind", KINDS)
def test_the_logical_ref_resolves_in_the_epic_root_alone(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    feature = paths.space_for(fixture.root).root / FEATURE
    feature.mkdir(parents=True)
    (feature / "feature.yaml").write_text(FEATURE_YAML)
    seed_epic(fixture, "old", where=feature)
    epic = seed_epic(fixture, "demo")
    found = resolve_logical_at("epic:demo#D1", fixture.root)
    assert found is not None and found.path == epic
    assert resolve_logical_at("epic:old#D2", fixture.root) is None


@pytest.mark.parametrize("kind", KINDS)
def test_the_epic_journal_reads_and_writes_the_epic_root(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    seed_epic(fixture)
    assert resolve_journal_read_path(fixture.root, "epic", "demo") == (
        paths.epic_read_root(fixture.root) / JOURNAL_REL
    )
    assert journal_path(fixture.root, "epic", "demo") == (
        paths.epic_write_root(fixture.root) / JOURNAL_REL
    )


@pytest.mark.parametrize("kind", KINDS)
def test_the_locators_reach_the_epic_root(kind: str, tmp_path: Path) -> None:
    from fr.artifacts.registry import iter_artifact_paths

    fixture = placed(kind, tmp_path)
    epic = seed_epic(fixture)
    journal = paths.epic_read_root(fixture.root) / JOURNAL_REL
    assert journal in list(iter_artifact_paths(fixture.root, "journal"))
    assert epic in list(iter_artifact_paths(fixture.root, "epic"))


@pytest.mark.parametrize("kind", KINDS)
def test_settings_paths_names_the_epic_root(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    epic_root = paths.epic_write_root(fixture.root)
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root)}
    cwd = Path.cwd()
    os.chdir(fixture.root)
    try:
        result = CliRunner().invoke(app, ["settings", "paths", "--json"], env=env)
    finally:
        os.chdir(cwd)
    assert result.exit_code == 0, result.output
    import json

    answers = json.loads(result.stdout)  # a note for a feature not started is on stderr
    assert answers[paths.shell_name("epic")] == str(epic_root)
