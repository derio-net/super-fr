"""rework_create finds its artifact root through the resolver, not `.parent` walks (p2-r2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr import plan_rework
from fr.artifacts.layout import layout_of
from fr.artifacts.paths import QUIET, ArtifactSpace

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import _home
from tests.unit.settings_repo import feature_id_of, git

__all__ = ["_home", "clean_quiet"]


def test_a_quiet_feature_root_is_found_below_the_real_repo_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "tracking"
    froot = root / "features/2026-12/x"
    parent = froot / "plans/p"
    for plan in (parent, froot / "plans/p-rework-1"):
        plan.mkdir(parents=True)
        (plan / "_meta.yaml").write_text("schema_version: 2\n")
    (froot / "feature.yaml").write_text("fr_schema: 1\nbranch: feat/x\n")
    space = ArtifactSpace(QUIET, root, "2026-12-x")
    monkeypatch.setattr(plan_rework, "layout_for", lambda r: layout_of(space))

    found = plan_rework._feature_of(parent, root)
    assert found is not None
    layout, fid = found
    assert layout.emitted("", feature=fid) == froot
    assert plan_rework._next_rework_number(parent, layout, fid) == 2


def test_a_rework_of_a_merged_plan_is_a_plan_of_the_features_own_branch(
    clean_quiet: CleanProduct,
) -> None:
    """A merged feature's directory is frozen (spec 2026-12-12-fr-branch-layout R7)."""
    quiet = clean_quiet
    quiet.feature("a")
    quiet.write("a", {"spec.md": "# a\n\n## Implementation Plans\n\n| Plan | Repo | File |"
                                 " Depends on |\n|---|---|---|---|\n"})  # fmt: skip
    parent = quiet.complete_plan("a")
    quiet.fr_commit("a")
    quiet.merge("a")
    git(quiet.root, "checkout", "-q", "feat/view")
    there = quiet.feature_root("a").relative_to(quiet.wt).as_posix()
    before = git(quiet.wt, "rev-parse", f"HEAD:{there}").strip()

    plan = plan_rework.rework_create(parent, checkout=quiet.root)

    own = feature_id_of("view")
    assert plan.meta.plan == f"{own}--{parent.name}-rework-1"
    assert plan.dir == quiet.wt / f"features/{own[:7]}/view/plans/{parent.name}-rework-1"
    assert plan.meta.parent_plan == f"{feature_id_of('a')}--{parent.name}"
    assert "rework" not in quiet.at("a", "spec").read_text()
    assert git(quiet.wt, "rev-parse", f"HEAD:{there}").strip() == before
    assert plan.repo_root == quiet.root
    second = plan_rework.rework_create(parent, checkout=quiet.root)
    assert second.dir.name == f"{parent.name}-rework-2"


def test_a_plan_outside_every_plan_home_has_no_feature_root(tmp_path: Path) -> None:
    stray = tmp_path / "elsewhere" / "p"
    stray.mkdir(parents=True)
    assert plan_rework._feature_of(stray, tmp_path) is None
    assert plan_rework._feature_of(stray, None) is None
