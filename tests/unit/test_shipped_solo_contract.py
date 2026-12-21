"""The three shipped workflows are schema 2 with delivery continuation (spec
2026-12-batch-workflow-solo §A, §B, §D): the graphs of their version-1 definitions, the
documented station per step, and a cursor recorded on `@1` still resolving to the frozen
version-1 definition it was started against."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.workflow.check import check_workflow
from fr.workflow.model import Step, WorkflowManifest, parse_manifest
from fr.workflow.resolve import recorded_workflow

pytestmark = [  # the shipped tree itself, whatever the host set
    pytest.mark.shipped_defaults,
    pytest.mark.own_artifacts,
]

REPO = Path(__file__).resolve().parents[2]
SHIPPED = REPO / "plugins/super-fr/defaults/workflows"
FROZEN = REPO / "packages/fr/src/fr/workflow/v1"

STATIONS = {
    "fr-goal": {
        "brainstorm": "product-owner",
        "spec-review": "reviewer",
        "plan": "architect",
        "plan-review": "engine",
        "implement": "engine",
        "implement-phase": "developer",
        "review-phase": "reviewer",
        "journal-check": "engine",
        "lens-review": "reviewer",
        "deliver": "developer",
    },
    "fr-goal-light": {
        "brainstorm": "product-owner",
        "plan": "architect",
        "spec-plan-review": "reviewer",
        "plan-review": "engine",
        "implement": "engine",
        "implement-phase": "developer",
        "review-phase": "reviewer",
        "journal-check": "engine",
        "lens-review": "reviewer",
        "deliver": "developer",
    },
    "fr-debugging": {"debug": "developer", "review": "reviewer", "deliver": "developer"},
}


def _shape(path: Path) -> WorkflowManifest:
    return parse_manifest(path.read_text())


def _graph(steps: tuple[Step, ...]) -> list[tuple[str, str, tuple[str, ...], str | None, list]]:
    return [(s.id, s.kind, tuple(s.needs), s.for_each, _graph(s.steps)) for s in steps]


def _walk(steps: tuple[Step, ...]):
    for s in steps:
        yield s
        yield from _walk(s.steps)


@pytest.mark.parametrize("name", sorted(STATIONS))
def test_each_default_is_schema_two_with_the_graph_it_had(name: str) -> None:
    shape, frozen = _shape(SHIPPED / f"{name}.yaml"), _shape(FROZEN / f"{name}.yaml")
    assert (shape.schema_version, shape.continuation, shape.staffing) == (2, "delivery", "solo")
    assert shape.coordinator is None  # solo by default: no coordinator without a reason
    assert frozen.schema_version == 1
    assert _graph(shape.steps) == _graph(frozen.steps)
    assert {s.id: s.station for s in _walk(shape.steps)} == STATIONS[name]
    executing = {s.id: (s.agent, s.skills, s.emits, s.evidence, s.tier) for s in _walk(shape.steps)
                 if not s.steps}  # fmt: skip
    assert executing == {
        s.id: (s.agent, s.skills, s.emits, s.evidence, s.tier)
        for s in _walk(frozen.steps)
        if not s.steps
    }
    assert check_workflow(shape, REPO) == []


@pytest.mark.parametrize("name", sorted(STATIONS))
def test_a_version_one_cursor_reads_its_frozen_definition(name: str, tmp_path: Path) -> None:
    assert recorded_workflow(f"{name}@1", tmp_path).schema_version == 1
    assert recorded_workflow(f"{name}@2", tmp_path).schema_version == 2


def test_the_wheel_copy_is_the_canonical_default() -> None:
    wheel = REPO / "packages/fr/src/fr/defaults/workflows"
    for name in STATIONS:
        assert (wheel / f"{name}.yaml").read_bytes() == (SHIPPED / f"{name}.yaml").read_bytes()
