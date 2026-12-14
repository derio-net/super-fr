"""`fr spec status` outside `repo`: every spec of the branch, each by its id (spec
2026-12-12-fr-branch-layout R20)."""

from __future__ import annotations

import pytest
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.clean_product import clean_stealthy as stealthy
from tests.unit.placement_product import _home
from tests.unit.settings_repo import git

__all__ = ["_home", "quiet", "stealthy"]


@pytest.fixture(params=["quiet", "stealthy"])
def product(request: pytest.FixtureRequest) -> CleanProduct:
    made: CleanProduct = request.getfixturevalue(request.param)
    for name in ("a", "b"):
        made.feature(name)
        made.write(name, {"spec.md": f"---\nfr_schema: 3\n---\n# The {name}\n"})
    return made


@pytest.mark.parametrize("branch", ["feat/none", "feat/a"])
def test_all_is_every_spec_by_its_id(product: CleanProduct, branch: str) -> None:
    """In a checkout of no feature, and in one of the two."""
    git(product.root, "checkout", "-q", *(["-b"] if branch == "feat/none" else []), branch)
    result = CliRunner().invoke(app, ["spec", "status", "--all", "--no-gh"])
    assert result.exit_code == 0, result.output
    heads = [line for line in result.output.splitlines() if line.startswith("**Spec progress**")]
    assert heads == [f"**Spec progress** — `{product.feature_id(n)}`" for n in ("a", "b")]


def test_one_spec_named_by_its_path_is_headed_by_its_id(product: CleanProduct) -> None:
    spec = product.feature_root("a") / "spec.md"
    result = CliRunner().invoke(app, ["spec", "status", str(spec), "--no-gh"])
    assert f"`{product.feature_id('a')}`" in result.output, result.output
