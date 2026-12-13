"""Callers that must not trust a feature directory that is a link, nor a fold of a history
that is not theirs (phase 2 review p2-r6, p2-r7 of 2026-12-12-fr-branch-layout)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fr.acceptance.fold import FoldError, fold
from fr.artifacts.layout import feature_holding, layout_for
from fr.change.read import FragmentProblemError, located
from fr.cli import app
from typer.testing import CliRunner

from tests.fixture_loader import unit_fixture
from tests.unit.test_placement_merged import Product, _home, quiet, stealthy

__all__ = ["_home", "quiet", "stealthy"]


def _linked(product: Product, outside: Path, fid: str) -> Path:
    outside.mkdir(parents=True, exist_ok=True)
    features = layout_for(product.root).features_dir
    features.mkdir(exist_ok=True)
    (features / fid).symlink_to(outside, target_is_directory=True)
    return features / fid


def test_a_change_fragment_behind_a_link_is_a_fragment_problem(
    quiet: Product, tmp_path: Path
) -> None:
    _linked(quiet, tmp_path / "outside", "feat__link")
    with pytest.raises(FragmentProblemError) as e:
        located(quiet.root, "feat/link")
    assert e.value.field == "a symlink or a path outside the root"
    assert str(tmp_path) not in str(e.value)  # it reaches a published PR body


def test_apply_refuses_an_archived_plan_named_through_a_linked_feature(
    quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = tmp_path / "outside"
    link = _linked(quiet, outside, "feat__link")
    rel = layout_for(quiet.root).rel("plan-archived", "2026-05-09-fixture-minimal")
    shutil.copytree(unit_fixture("v2_plan_minimal"), outside / rel)
    monkeypatch.chdir(quiet.root)
    result = CliRunner().invoke(app, ["apply", str(link / rel)])
    assert result.exit_code == 2, result.output
    assert "archived" in result.output


@pytest.mark.parametrize("which", ["quiet", "stealthy"])
def test_the_fold_of_the_product_refuses_pending_rows_outside_repo(
    which: str, request: pytest.FixtureRequest
) -> None:
    product: Product = request.getfixturevalue(which)
    with pytest.raises(FoldError, match="off the product branches"):
        fold(product.root)
    fold(product.root, include_pending=False)


def test_a_run_another_feature_holds_names_that_feature(quiet: Product) -> None:
    layout = layout_for(quiet.root)
    other = layout.feature_for_branch("fix/other")
    run = layout.path("run", "r1", feature=other)
    run.parent.mkdir(parents=True)
    run.write_text("run: r1\n")
    layout.bookkeeping(other).claim("fix/other", None)
    found = feature_holding(quiet.root, "run", "r1")
    assert found is not None
    assert (found[0].id, found[0].branch) == (other, "fix/other")
    assert feature_holding(quiet.root, "run", "r2") is None
