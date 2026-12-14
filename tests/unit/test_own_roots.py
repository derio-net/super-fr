"""`tests/own_roots.py`: a test reads this repo's own artifacts and configuration from
wherever the repo keeps them, and fails when it cannot reach them (spec
2026-12-09-quiet-cutover R25, R26). Every repo is a local sandbox with a bare origin."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT

from tests import own_roots
from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.placement_product import _home, _row
from tests.unit.settings_repo import feature_id_of, git, make_repo
from tests.unit.test_placement_quiet import QUIET

__all__ = ["_home", "quiet"]


def test_under_repo_both_roots_are_the_checkout(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    assert own_roots.own_config_root(repo, tmp_path / "c") == repo
    assert own_roots.own_artifact_root(repo, tmp_path / "a") == repo


def test_under_quiet_the_artifacts_are_laid_out_as_under_repo(
    quiet: CleanProduct, tmp_path: Path
) -> None:
    quiet.feature("a", rows=[_row("alpha-spins")])
    quiet.merge("a")
    root = own_roots.own_artifact_root(quiet.root, tmp_path / "arts")
    assert root == tmp_path / "arts"
    assert (root / "docs/acceptance/features" / f"{feature_id_of('a')}.yaml").is_file()
    assert not (root / "feature.yaml").exists()
    assert ARTIFACT_ROOT  # the layout is the repo's own


def test_under_quiet_the_configuration_comes_from_fr_config(
    quiet: CleanProduct, tmp_path: Path
) -> None:
    root = own_roots.own_config_root(quiet.root, tmp_path / "cfg")
    assert root == tmp_path / "cfg"
    assert "placement: quiet" in (root / ".fr" / "settings.yaml").read_text()
    assert QUIET


def test_an_unfetched_fr_config_fails_naming_the_fetch(quiet: CleanProduct, tmp_path: Path) -> None:
    quiet.feature("a")
    git(quiet.root, "update-ref", "-d", "refs/remotes/origin/fr-config")
    with pytest.raises(own_roots.OwnRootError, match="git fetch origin fr-config"):
        own_roots.own_config_root(quiet.root, tmp_path / "cfg")
    with pytest.raises(own_roots.OwnRootError, match="git fetch origin fr-config"):
        own_roots.own_artifact_root(quiet.root, tmp_path / "arts")


# --- p7-r8: never a silent shadow, never an empty tree ---------------------------------


def test_a_path_two_feature_roots_hold_is_refused_naming_both(
    quiet: CleanProduct, tmp_path: Path
) -> None:
    for name in "ab":
        quiet.feature(name, rows=[_row(f"row-{name}")])
        quiet.write(name, {"feature.yaml": (
            f"fr_schema: 1\nbranch: feat/{name}\nformerly: {{spec: same}}\n")})  # fmt: skip
    with pytest.raises(own_roots.OwnRootError, match="is in two features"):
        own_roots.own_artifact_root(quiet.root, tmp_path / "arts")


def test_an_empty_artifact_tree_is_refused(quiet: CleanProduct, tmp_path: Path) -> None:
    """A quiet repo whose `origin/fr` holds no feature root yields no tree to pass over."""
    with pytest.raises(own_roots.OwnRootError, match="no artifact"):
        own_roots.own_artifact_root(quiet.root, tmp_path / "arts")
