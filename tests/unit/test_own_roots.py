"""`tests/own_roots.py`: a test reads this repo's own artifacts and configuration from
wherever the repo keeps them, and fails when it cannot reach them (spec
2026-12-09-quiet-cutover R25, R26). Every repo is a local sandbox with a bare origin."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT

from tests import own_roots
from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_merged import Product, _home, _row, quiet
from tests.unit.test_placement_quiet import QUIET

__all__ = ["_home", "quiet"]


def test_under_repo_both_roots_are_the_checkout(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    assert own_roots.own_config_root(repo, tmp_path / "c") == repo
    assert own_roots.own_artifact_root(repo, tmp_path / "a") == repo


def test_under_quiet_the_artifacts_are_laid_out_as_under_repo(
    quiet: Product, tmp_path: Path
) -> None:
    quiet.feature("a", rows=[_row("alpha-spins")])
    quiet.merge("a")
    root = own_roots.own_artifact_root(quiet.root, tmp_path / "arts")
    assert root == tmp_path / "arts"
    assert (root / "docs" / "acceptance" / "features" / "a.yaml").is_file()
    assert not (root / "OWNER").exists()
    assert ARTIFACT_ROOT  # the layout is the repo's own


def test_under_quiet_the_configuration_comes_from_fr_config(quiet: Product, tmp_path: Path) -> None:
    root = own_roots.own_config_root(quiet.root, tmp_path / "cfg")
    assert root == tmp_path / "cfg"
    assert "placement: quiet" in (root / ".fr" / "settings.yaml").read_text()
    assert QUIET


def test_an_unfetched_fr_config_fails_naming_the_fetch(quiet: Product, tmp_path: Path) -> None:
    quiet.feature("a")
    git(quiet.root, "update-ref", "-d", "refs/remotes/origin/fr-config")
    with pytest.raises(own_roots.OwnRootError, match="git fetch origin fr-config"):
        own_roots.own_config_root(quiet.root, tmp_path / "cfg")
    with pytest.raises(own_roots.OwnRootError, match="git fetch origin fr-config"):
        own_roots.own_artifact_root(quiet.root, tmp_path / "arts")


# --- p7-r8: never a silent shadow, never an empty tree ---------------------------------


def _plant(product: Product, name: str, rel: str, text: str) -> None:
    path = product.feature_root(name) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    product.fr_commit(name)


def test_a_path_two_feature_roots_hold_is_refused_naming_both(
    quiet: Product, tmp_path: Path
) -> None:
    quiet.feature("a")
    quiet.feature("b")
    rel = f"{ARTIFACT_ROOT}/journals/plans/same.md"
    _plant(quiet, "a", rel, "# Journal: a\n")
    _plant(quiet, "b", rel, "# Journal: b\n")
    with pytest.raises(own_roots.OwnRootError, match=r"feat__a.*feat__b|feat__b.*feat__a"):
        own_roots.own_artifact_root(quiet.root, tmp_path / "arts")


def test_an_empty_artifact_tree_is_refused(quiet: Product, tmp_path: Path) -> None:
    """A quiet repo whose `origin/fr` holds no feature root yields no tree to pass over."""
    with pytest.raises(own_roots.OwnRootError, match="no artifact"):
        own_roots.own_artifact_root(quiet.root, tmp_path / "arts")
