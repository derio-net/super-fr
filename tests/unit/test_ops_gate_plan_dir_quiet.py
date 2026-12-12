"""Under quiet the gate reads the run's plan from its feature root, and a product workspace
that holds the same plan path refuses only when its copy differs (cut-over, 2026-12-11).

Between the move to quiet and the PR that removes the artifacts from the default branch,
every product workspace cut from it still holds `docs/fr/plans/<slug>`. Refusing any copy
deadlocked the cut-over's own gate: the removal is a later op of the same stage. A copy
byte-equal to the feature root's is the same plan, so R16's one-directory rule holds; a
copy that differs in any file, or holds a file the other lacks, still refuses."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops import placement as ops_placement
from fr.ops.gate import GateTarget, StageFailed
from fr.run.model import RunState, StepRecord

PLAN = f"{ARTIFACT_ROOT}/plans/2026-01-01-p"


def _target(feature_root: Path) -> GateTarget:
    state = RunState(
        run="run-1",
        workflow="fr-goal@1",
        branch="feat/x",
        started="2026-12-01T00:00:00+00:00",
        cursor="deliver",
        steps={"deliver": StepRecord(state="done")},
    )
    return GateTarget(
        run=state,
        repo="derio-net/example",
        pr=1,
        plan_rel=PLAN,
        profile="ops",
        primary=feature_root.parent,
        placement="quiet",
        owner_branch="feat/x",
        feature_root=feature_root,
    )


def _plan(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / PLAN / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


FILES = {"_meta.yaml": "spec: s\n", "ops.yaml": "- id: a\n", "01.yaml": "phase: 1\n"}


@pytest.fixture
def roots(tmp_path: Path) -> tuple[Path, Path]:
    feature, workspace = tmp_path / "feature", tmp_path / "ws"
    _plan(feature, FILES)
    workspace.mkdir()
    return feature, workspace


def test_a_workspace_without_the_plan_reads_the_feature_roots(roots: tuple[Path, Path]) -> None:
    feature, workspace = roots
    assert ops_placement.plan_dir(_target(feature), workspace) == feature / PLAN


def test_a_byte_equal_copy_in_the_workspace_is_the_same_plan(roots: tuple[Path, Path]) -> None:
    feature, workspace = roots
    _plan(workspace, FILES)
    assert ops_placement.plan_dir(_target(feature), workspace) == feature / PLAN


@pytest.mark.parametrize(
    "copy",
    [
        {**FILES, "ops.yaml": "- id: b\n"},  # an op changed
        {**FILES, "02.yaml": "phase: 2\n"},  # a file the feature root lacks
        {k: v for k, v in FILES.items() if k != "01.yaml"},  # a file it holds is missing
    ],
    ids=["changed", "extra", "missing"],
)
def test_a_differing_copy_in_the_workspace_still_refuses(
    roots: tuple[Path, Path], copy: dict[str, str]
) -> None:
    feature, workspace = roots
    _plan(workspace, copy)
    with pytest.raises(StageFailed) as caught:
        ops_placement.plan_dir(_target(feature), workspace)
    assert "differs" in str(caught.value)
    assert caught.value.code == 2
