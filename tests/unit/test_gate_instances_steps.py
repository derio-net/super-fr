"""Test Plan step tags naming a gate instance, the probe pointer and the untagged-step
rule (spec 2026-11-29-tester-gate-walker R2, R18)."""

from __future__ import annotations

import pytest
from fr.ops.testplan import (
    TestPlanInstanceError,
    check_step_instances,
    effective_step_gate,
    steps_gated,
)
from fr.spec import Step, test_plan_steps


def _steps(*items: str) -> list[Step]:
    return test_plan_steps("# S\n\n## Test Plan\n\n" + "\n".join(items) + "\n")


def test_a_tag_names_an_instance() -> None:
    (step,) = _steps("1. [tester@staging] (probe: a, b) (rows: r1) print it")
    assert step.gate == "tester@staging"
    assert step.probes == ("a", "b")
    assert step.rows == ("r1",)
    assert step.text == "print it"


def test_a_probe_pointer_after_the_op_pointer() -> None:
    (step,) = _steps("1. [ops-post] (op: o1) (probe: p) do it")
    assert (step.op, step.probes, step.text) == ("o1", ("p",), "do it")


def test_a_malformed_instance_tag_stays_text() -> None:
    (step,) = _steps("1. [tester@Prod] x")
    assert step.gate is None and step.text == "[tester@Prod] x"


def test_effective_step_gate_without_envs_is_unchanged() -> None:
    tagged = Step(1, "x", "tester")
    plain = Step(2, "y")
    both = frozenset({"developer", "ops-post", "tester"})
    assert effective_step_gate(tagged, both) == "tester"
    assert effective_step_gate(Step(1, "x", "ops-post"), frozenset()) == "ops-post"
    assert effective_step_gate(plain, both) == "ops-post"
    assert effective_step_gate(plain, frozenset({"tester", "developer"})) == "tester"
    assert effective_step_gate(plain, frozenset({"developer"})) is None
    assert effective_step_gate(plain, frozenset({"tester@staging"})) is None
    assert effective_step_gate(Step(3, "z", "tester@staging"), both) == "tester@staging"


def test_steps_gated_filters_by_instance() -> None:
    steps = [Step(1, "a", "tester@staging"), Step(2, "b", "tester"), Step(3, "c", "ops-post@prod")]
    gates = frozenset({"tester", "tester@staging", "ops-post@prod"})
    assert [s.n for s in steps_gated(steps, gates, "tester")] == [2]
    assert [s.n for s in steps_gated(steps, gates, "tester@staging")] == [1]
    assert [s.n for s in steps_gated(steps, gates, "ops-post@prod")] == [3]


def test_an_untagged_step_is_refused_when_envs_are_declared() -> None:
    steps = [Step(1, "a", "tester@staging"), Step(2, "b")]
    with pytest.raises(TestPlanInstanceError, match="step 2"):
        check_step_instances(steps, ("staging",))
    check_step_instances([Step(1, "a")], ())


def test_a_step_naming_an_undeclared_env_is_refused() -> None:
    with pytest.raises(TestPlanInstanceError, match=r"step 1 .*'prod'"):
        check_step_instances([Step(1, "a", "tester@prod")], ("staging",))
    with pytest.raises(TestPlanInstanceError, match="step 1"):
        check_step_instances([Step(1, "a", "ops-post@prod")], ())
    check_step_instances([Step(1, "a", "tester"), Step(2, "b", "ops-post@staging")], ("staging",))
