"""Line budget for five held modules (spec 2026-11-16 architecture-review-sweep, R12).

A budget is a review trigger, not a ceiling for the codebase. The module may not grow
past its budget, and the budget may not sit more than `MAX_HEADROOM` lines above the
module, so an extraction lowers it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]
SRC = "packages/fr/src/fr/"
MAX_HEADROOM = 400

BUDGETS: dict[str, int] = {
    # run-write-ledger (#1515): the write ledger moved to fr/run/writes.py
    # run-verdict (#1519): slice 1 moved the derived verifiers to fr/run, slice 2 the lookup,
    # slice 3 the deliver gates (fr/run/deliver.py), slice 4 the briefs (fr/run/brief.py),
    # slice 5 the evidence verifiers (fr/run/evidence/), slice 6 (the last of #1519) the gate
    # provenance (fr/run/provenance.py): 4091 lines, +20 headroom
    # 4123 (consumer-ci-pin #1910, +12): `fr run start` repins the consumer pipeline before
    # isolation and before the run file (spec 2026-12-02-consumer-ci-pin R6, R7); the logic
    # and the commit live in fr/run/repin.py, run_cmd keeps the two calls and the refusal.
    # 4135 (omp-harness, +12): `fr run dispatch-model`, the read-only command the omp extension
    # asks for a subagent's bound model (spec 2026-12-15-omp-harness); its logic lives in
    # fr/run/dispatch_model.py, run_cmd keeps the command shell. The module is 4134 lines.
    # 4170 (review-convergence, +35): `fr run fix-check` opens a round of a held review over a
    # fix (spec 2026-12-batch-review-convergence R1); the round and its return
    # live in fr/run/fix_check.py, the limit in fr/run/review_limit.py; run_cmd keeps the
    # command shell, two imports and two calls of the findings witness. The module is 4169 lines.
    f"{SRC}commands/run_cmd.py": 4170,
    # +25 each: batch closeout-truth (gh#1494/#1496/#1497/#1569) changes the close-out steps
    # these modules hold; the split they need is #1516 (hand-back and close-out leaves).
    # triage_batch_cmd.py, 8300: main's landing-method `_landing_hold` (spec 2026-11-26 R2,
    # +25 to 8250) merged with S1's (event-driven-a-la-carte) guarded-key and state-home
    # reads; the merged module is 8292 lines.
    # 8320: closeout-state lens fixes (take-back dedupe, a returned repo with no clone is held).
    # 8460 (#1520 phase 1, +140): the driver's composition root (`command_ports()` and its
    # call-time lookups, spec 2026-11-28-arch-triage-ports R2) lands here before the driver
    # leaves; the module is 8450 lines. Phases 2-4 move the class out and lower it.
    # 8172 (#1520 step 2): the export section left for triage/wave_driver_export.py; the
    # module is 8152 lines, +20 headroom.
    # 6637 (#1520 step 3): the reach, lease, snapshot and reads sections left for
    # triage/wave_driver_{reach,snapshot,reads}.py; the module is 6617 lines, +20 headroom.
    # 4107 (#1520 step 4): the execute, recovery and queue sections and the class left for
    # triage/wave_driver{,_execute,_recovery,_queue,_items}.py; the module is 4087 lines,
    # +20 headroom.
    # 3569 (#1520 step 5): dispatch_batch and the preflight it shares left for
    # triage/batch_{dispatch,preflight}.py; the module is 3549 lines, +20 headroom.
    # 2952 (#1520 step 6): adopt_batch and its helpers left for triage/batch_adopt.py; the
    # module is 2932 lines, +20 headroom. 2979 (#1520 review p6-r3): the dispatch and adopt
    # delegates spell out their keywords so mypy checks every call. 2972 (lens l-simplicity-r1,
    # r2): a dead delegate and re-export left; 2952 lines, +20 headroom. 2995 (spec
    # 2026-12-herdr-core-runner R7, R9-R11): replace takes --discard-drafts, --to and
    # --source-gone and records a cross-host move; the runner choice itself lives in
    # triage/replace_runner.py; 2990 lines. 2487 (gates-and-queue review p5-r5, merged with
    # main's replace work): the `repo` placement's collected close-out and its verb left;
    # 2467 lines, +20 headroom.
    f"{SRC}commands/triage_batch_cmd.py": 2487,
    # isolation/local.py: 3200 -> 2125 after runner, reap, branchrefs and landing left it (#1517);
    # 2125 -> 1735 after gc moved to GcSweeper in isolation/gc.py (#1521).
    f"{SRC}isolation/local.py": 1735,
    # #1518 split self-review, the spec table, rework and the refactor-gate read out.
    f"{SRC}plan_ops.py": 700,
    # #1516 split the value types, the wave-export leaf and the hand-back decisions out.
    # 1420 (gates-and-queue review p5-r5): the `repo` placement's collected close-out planning
    # left; 1400 lines, +20 headroom. 1430 (spec 2026-12-batch-workflow-solo §D): the typed
    # dependency and close-out joins are read in the snapshot (`wave_driver_snapshot`) and
    # decided in `fr.verification.lifecycle`; the pass keeps only the two fields it consults.
    f"{SRC}triage/batch_drive.py": 1430,
}

HELD: frozenset[str] = frozenset(
    f"{SRC}{m}"
    for m in (
        "commands/run_cmd.py",
        "commands/triage_batch_cmd.py",
        "isolation/local.py",
        "plan_ops.py",
        "triage/batch_drive.py",
    )
)
"""The modules R12 holds. A module leaves this set only when the report's plan for it is
done, in a diff that says so: dropping its budget line alone fails."""


def unheld(budgets: dict[str, int]) -> set[str]:
    """Held modules with no budget, and budgets for a module that is not held."""
    return set(HELD) ^ set(budgets)


def test_every_held_module_has_a_budget() -> None:
    assert unheld(BUDGETS) == set()


def test_a_dropped_or_renamed_budget_is_reported() -> None:
    """The planted cases: a budget line deleted, and one renamed to another path."""
    dropped = {k: v for k, v in BUDGETS.items() if not k.endswith("plan_ops.py")}
    assert unheld(dropped) == {f"{SRC}plan_ops.py"}
    renamed = {**dropped, f"{SRC}plan_operations.py": 2600}
    assert unheld(renamed) == {f"{SRC}plan_ops.py", f"{SRC}plan_operations.py"}


def budget_problem(lines: int, budget: int) -> str | None:
    """Why `lines` against `budget` fails, or None when it holds."""
    if lines > budget:
        return f"{lines} lines is over its budget of {budget}"
    if budget - lines > MAX_HEADROOM:
        return f"budget {budget} is more than {MAX_HEADROOM} above {lines} lines: lower the budget"
    return None


def test_budget_problem_fires_on_planted_numbers() -> None:
    assert "over its budget" in (budget_problem(8901, 8900) or "")
    assert "lower the budget" in (budget_problem(8400, 8900) or "")
    assert budget_problem(8862, 8900) is None
    assert budget_problem(8500, 8900) is None


@pytest.mark.parametrize("path", sorted(BUDGETS))
def test_module_is_within_its_budget(path: str) -> None:
    lines = len((ROOT / path).read_text().splitlines())
    problem = budget_problem(lines, BUDGETS[path])
    assert problem is None, (
        f"{path}: {problem}. Move the new code into the module the report "
        "2026-11-16-architecture-review (in repo/audits/ on the fr branch) names, or change the "
        "budget in this diff and say why in the PR."
    )
