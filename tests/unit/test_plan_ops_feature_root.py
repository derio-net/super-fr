"""rework_create finds its artifact root through the resolver, not `.parent` walks (p2-r2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr import plan_rework
from fr.artifacts.layout import layout_of
from fr.artifacts.paths import ARTIFACT_ROOT, QUIET, ArtifactSpace


def test_a_quiet_feature_root_is_found_below_the_real_repo_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "tracking"
    froot = root / "features" / "feat__x"
    parent = froot / f"{ARTIFACT_ROOT}/implemented/plans/2026-01-01-p"
    parent.mkdir(parents=True)
    (froot / f"{ARTIFACT_ROOT}/plans/2026-01-01-p-rework-1").mkdir(parents=True)
    space = ArtifactSpace(QUIET, root, "feat__x")
    monkeypatch.setattr(plan_rework, "layout_for", lambda r: layout_of(space))

    found = plan_rework._feature_of(parent, root)
    assert found is not None
    layout, fid = found
    assert layout.emitted("", feature=fid) == froot
    assert plan_rework._next_rework_number(parent, layout, fid) == 2


def test_a_plan_outside_every_plan_home_has_no_feature_root(tmp_path: Path) -> None:
    stray = tmp_path / "elsewhere" / "p"
    stray.mkdir(parents=True)
    assert plan_rework._feature_of(stray, tmp_path) is None
    assert plan_rework._feature_of(stray, None) is None
