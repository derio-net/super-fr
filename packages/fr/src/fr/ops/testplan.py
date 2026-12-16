"""A Test Plan step's effective gate (spec 2026-10-22-fr-ops R12, §G).

A step's literal tag (`[ops-post]`/`[tester]`, parsed by `fr.spec.test_plan_steps`)
wins. An untagged step takes `ops-post` when the run's effective gates (its `Exit`,
with the R13 promotion) include it, else `tester` when they include that, else it
stays ungated and is handled exactly as before.

A tag may name a gate instance, `[tester@staging]` (spec 2026-11-29-tester-gate-walker
R2), and the effective gate is then that instance string. In a spec that declares
environments every step names its instance (`check_step_instances`).
"""

from __future__ import annotations

from collections.abc import Iterable, Set

from fr.gates import POST_MERGE_OPS_GATE as OPS
from fr.gates import GateInstance
from fr.spec import Step


class TestPlanInstanceError(ValueError):
    """A Test Plan step that breaks the instance rule (R2), naming the step."""

    __test__ = False


def effective_step_gate(step: Step, exit_gates: Set[str]) -> str | None:
    """The gate instance that owns `step` under a run whose effective gates are
    `exit_gates`: its tag's, else the unscoped ops-post instance when the exit holds it,
    else the unscoped tester instance when it holds that, else `None`."""
    if step.gate is not None:
        return step.gate
    if OPS in exit_gates:
        return OPS
    if "tester" in exit_gates:
        return "tester"
    return None


def steps_gated(steps: Iterable[Step], exit_gates: Set[str], gate: str) -> list[Step]:
    """The steps whose effective gate is the instance `gate`, in order (a bare gate
    names its unscoped instance)."""
    return [s for s in steps if effective_step_gate(s, exit_gates) == gate]


def check_step_instances(steps: Iterable[Step], envs: tuple[str, ...]) -> None:
    """Refuse a step whose tag names an environment `envs` does not declare and, when
    `envs` declares any, an untagged step (R2). `TestPlanInstanceError` names the step."""
    for step in steps:
        if step.gate is None:
            if envs:
                raise TestPlanInstanceError(
                    f"Test Plan step {step.n} has no gate tag, and the spec declares "
                    f"environments ({', '.join(envs)}): tag it `[<gate>]` or `[<gate>@<env>]`"
                )
            continue
        try:
            env = GateInstance.parse(step.gate).env
        except ValueError as e:
            raise TestPlanInstanceError(f"Test Plan step {step.n}'s tag: {e}") from e
        if env is not None and env not in envs:
            raise TestPlanInstanceError(
                f"Test Plan step {step.n} names environment {env!r}, which the spec's "
                f"## Verification does not declare (environments: {', '.join(envs) or 'none'})"
            )
