"""The DevOps stage as two units (spec 2026-12-09-gates-and-queue R29c, R29f):
`fr ops gate --gate ops-pre` runs stages 1-2 and never waits for the merge; `--gate
ops-post[@<env>]` runs stage 3 at the head the forge says merged and that instance's stages
4-6, and nothing else."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.ops.gate import POST_UNIT, PRE_UNIT, STAGES, run

from tests.unit.test_ops_gate import (
    PLAN,
    FakeForge,
    _gate,
    _host,
    _labelled,
    _pre_merge_closed,
    _record_stages,
)
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture


def test_the_stages_split_into_a_pre_and_a_post_unit() -> None:
    assert [s.number for s in PRE_UNIT] == [1, 2]
    assert [s.number for s in POST_UNIT] == [3, 4, 5, 6, 7, 8]
    assert STAGES == (*PRE_UNIT, *POST_UNIT)


def test_the_pre_unit_passes_ops_pre_and_does_not_wait_for_the_merge(ops_root: Path) -> None:
    gate, host, tree, forge, prompt, said = _gate(ops_root, forge=FakeForge(queue_lands=False))
    result = run(gate, "ops-pre")
    assert result.ok and not result.waiting and result.ran == (1, 2), said
    assert _labelled(forge, "gate:ops-pre-passed")
    assert any("fr ops gate --run run-1 --gate ops-post" in line for line in said)
    assert _host(ops_root).stages() == {1}


def test_a_plan_with_no_pre_merge_op_passes_nothing(ops_root: Path) -> None:
    (ops_root / PLAN / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - {id: post, summary: after, phase: post-merge}\n"
    )
    gate, host, tree, forge, prompt, said = _gate(ops_root, forge=FakeForge(queue_lands=False))
    result = run(gate, "ops-pre")
    assert result.ok and result.ran == (1,), said
    assert not _labelled(forge, "gate:ops-pre-passed")
    assert any("no pre-merge op" in line for line in said)


def test_the_post_unit_runs_stage_3_and_its_instance_only(ops_root: Path) -> None:
    _record_stages(ops_root, 1)
    _pre_merge_closed(ops_root)
    gate, host, tree, forge, prompt, said = _gate(ops_root, up=True,
                                                  forge=FakeForge(state="MERGED"))  # fmt: skip
    result = run(gate, "ops-post")
    assert result.ok, said
    assert result.ran == (3, 4, 5, 6)
    assert 7 not in _host(ops_root).stages() and 8 not in _host(ops_root).stages()


def test_the_post_unit_refuses_an_unmerged_pr(ops_root: Path) -> None:
    _record_stages(ops_root, 1)
    gate, host, tree, forge, prompt, said = _gate(ops_root, up=True,
                                                  forge=FakeForge(state="OPEN"))  # fmt: skip
    result = run(gate, "ops-post")
    assert not result.ok and result.failed == 3 and result.code == 2
    assert "not merged" in result.why


def test_the_post_unit_refuses_an_instance_the_run_does_not_have(ops_root: Path) -> None:
    _record_stages(ops_root, 1)
    gate, host, tree, forge, prompt, said = _gate(ops_root, up=True,
                                                  forge=FakeForge(state="MERGED"))  # fmt: skip
    result = run(gate, "ops-post@prod")
    assert not result.ok and result.code == 2 and "ops-post@prod" in result.why


@pytest.mark.parametrize(
    ("given", "unit"),
    [
        ("ops-pre", "ops-pre"),
        ("ops-post", "ops-post"),
        ("ops-post@prod", "ops-post@prod"),
        ("devops@prod", "ops-post@prod"),
    ],  # fmt: skip
)
def test_the_gate_option_reads_both_units(given: str, unit: str) -> None:
    from fr.commands.ops_gate_cmd import _gate_unit

    assert _gate_unit(given) == unit


@pytest.mark.parametrize("given", ["tester", "ops-pre@prod", "nonsense!"])
def test_the_gate_option_refuses_anything_else(given: str) -> None:
    import typer
    from fr.commands.ops_gate_cmd import _gate_unit

    with pytest.raises((typer.Exit, SystemExit)):
        _gate_unit(given)
