"""The epic root and its two resolvers (spec 2026-12-09-epics-off-repo R2, R7; plan phase 1,
task 1), on real quiet and stealth fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.layout import layout_of

from tests.unit.epic_root_repos import placed, quiet_placed
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]


def test_the_constants() -> None:
    assert paths.EPIC_ROOT_DIR == "epics"
    assert paths.README_FILE == "README.md"


@pytest.mark.parametrize("kind", [paths.QUIET, paths.STEALTH])
def test_the_write_root_is_the_writer_space_root_plus_epics(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    space = paths.space_for(fixture.root)
    assert space.placement == kind
    assert paths.epic_write_root(fixture.root) == space.root / paths.EPIC_ROOT_DIR


@pytest.mark.parametrize("kind", [paths.QUIET, paths.STEALTH])
def test_the_read_root_is_the_reader_space_root_plus_epics(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)  # the placement's worktree exists: the live space
    assert paths.epic_read_root(fixture.root) == (
        paths.read_space(fixture.root).root / paths.EPIC_ROOT_DIR
    )


def test_under_repo_both_roots_are_the_toplevel(tmp_path: Path) -> None:
    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    assert paths.epic_write_root(root) == root
    assert paths.epic_read_root(root) == root


def test_a_detached_checkout_reads_the_snapshot_and_makes_no_worktree(tmp_path: Path) -> None:
    fixture = quiet_placed(tmp_path)
    git(fixture.root, "checkout", "-q", "--detach")
    before = git(fixture.root, "worktree", "list")
    got = paths.epic_read_root(fixture.root)
    space = paths.read_space(fixture.root)
    assert paths.is_snapshot(space)
    assert got == space.root / paths.EPIC_ROOT_DIR
    assert git(fixture.root, "worktree", "list") == before


@pytest.mark.parametrize("kind", [paths.QUIET, paths.STEALTH])
def test_no_feature_is_at_the_epic_root(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    space = paths.space_for(fixture.root)
    (space.root / paths.EPIC_ROOT_DIR).mkdir(parents=True, exist_ok=True)
    made = space.root / paths.FEATURES_DIR / "2026-12/x/feature.yaml"
    made.parent.mkdir(parents=True, exist_ok=True)
    made.write_text("fr_schema: 1\nbranch: feat/x\n")
    roots = [f.root for f in layout_of(space, fixture.root).features()]
    assert space.root / paths.EPIC_ROOT_DIR not in roots
    assert made.parent in roots
