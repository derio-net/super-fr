"""Callers that must not trust a feature directory that is a link, nor a fold of a history
that is not theirs (phase 2 review p2-r6, p2-r7 of 2026-12-12-fr-branch-layout)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fr.acceptance.fold import FoldError, fold
from fr.artifacts.layout import feature_holding
from fr.change.read import FragmentProblemError, located
from fr.cli import app
from typer.testing import CliRunner

from tests.fixture_loader import unit_fixture
from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.clean_product import clean_stealthy as stealthy
from tests.unit.placement_product import Product, _home
from tests.unit.settings_repo import feature_id_of

__all__ = ["_home", "quiet", "stealthy"]


def test_a_change_fragment_behind_a_link_is_a_fragment_problem(
    quiet: CleanProduct, tmp_path: Path
) -> None:
    quiet.feature("link")
    outside = tmp_path / "outside.yaml"
    outside.write_text("schema_version: 1\nbump: patch\nsummary: x\n")
    quiet.at("link", "change").symlink_to(outside)
    with pytest.raises(FragmentProblemError) as e:
        located(quiet.root, "feat/link")
    assert e.value.field == "a symlink or a path outside the root"
    assert str(tmp_path) not in str(e.value)  # it reaches a published PR body


def test_apply_refuses_the_plan_of_a_feature_that_is_closed_out(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    quiet.feature("done")
    plan = quiet.at("done", "plan", "p")
    shutil.copytree(unit_fixture("v2_plan_minimal"), plan)
    monkeypatch.chdir(quiet.root)
    assert CliRunner().invoke(app, ["apply", str(plan)]).exit_code == 0
    sha = quiet.merge("done")
    quiet.write("done", {"after-merge/merged.yaml": (
        f"- {{merged: {sha}, method: merge, pr: 1, closeout: true}}\n")})  # fmt: skip
    result = CliRunner().invoke(app, ["apply", str(plan)])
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


def test_a_run_another_feature_holds_names_that_feature(quiet: CleanProduct) -> None:
    quiet.feature("other")
    fid = feature_id_of("other")
    quiet.write("other", {"runs/other/run.yaml": f"run: {fid}\n"})
    found = feature_holding(quiet.root, "run", fid)
    assert found is not None
    assert (found.id, found.branch) == (fid, "feat/other")
    assert feature_holding(quiet.root, "run", f"{fid}--run-2") is None
