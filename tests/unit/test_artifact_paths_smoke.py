"""Smoke: the artifact path resolver exists (spec 2026-11-04-repo-feature-settings R1)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT


def test_the_resolver_answers_the_plans_dir_of_a_fresh_repo(tmp_path: Path) -> None:
    from fr.artifacts.layout import layout_of
    from fr.artifacts.paths import KIND_DIRS, ArtifactSpace, space_for

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    space = space_for(tmp_path)
    assert isinstance(space, ArtifactSpace)
    assert "plan" in KIND_DIRS
    assert layout_of(space, tmp_path).path("plan") == tmp_path / f"{ARTIFACT_ROOT}/plans"
