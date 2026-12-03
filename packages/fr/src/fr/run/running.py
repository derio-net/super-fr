"""The runs on this branch, and the review units running in them.

`runs_on_branch` is the one scan of the runs directory for cursors on the checked-out
branch (`fr run check --idle`, `fr push`, `fr lenses status` read it through
`fr.commands.run_cmd._runs_on_this_branch`). `running_review_targets` is the write-time
owner of a reviewer grammar (spec 2026-12-01-run-leftovers-phase R1a, review p1-r2):
`fr journal add` may journal a finding under a reviewer's id only while a review unit
of that grammar runs. Engine code: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fr.run.model import RUNS_REL, RunState, RunStateError, read_run_state
from fr.run.verdict import RunRefusal, Say

if TYPE_CHECKING:
    from fr.run.evidence.target import EvidenceTarget


def runs_on_branch(repo_root: Path) -> tuple[list[RunState], list[tuple[Path, str]]]:
    """`(runs, unreadable)`: every readable run whose `branch` is the one checked out
    here, and each cursor file fr could not read, with the cause.

    `state.branch`, never "every file in the runs dir": a workspace is a checkout of
    `main` and carries every cursor merged and not yet archived, and somebody else's
    cursor is nobody's business here. An unreadable file's branch cannot be told, so
    it is reported, never guessed; each caller decides what that means to it."""
    from fr.artifacts.paths import artifact_root
    from fr.run.adopt import current_branch

    branch = current_branch(repo_root)
    runs_dir = artifact_root(repo_root) / RUNS_REL
    if branch is None or not runs_dir.is_dir():
        return [], []
    found: list[RunState] = []
    unreadable: list[tuple[Path, str]] = []
    for candidate in sorted(runs_dir.glob("*.yaml")):
        try:
            state = read_run_state(candidate)
        except (RunStateError, OSError) as e:
            unreadable.append((candidate, f"{type(e).__name__}: {e}"))
            continue
        if state.branch == branch:
            found.append(state)
    return found, unreadable


def _refused(text: str) -> RunRefusal:
    return RunRefusal((Say(text, markup=False, soft_wrap=True),), 2)


def running_review_targets(repo_root: Path) -> list[EvidenceTarget | None] | None:
    """The target of every review unit running in a run on this branch (`None` for a
    running unit that reviews nothing: an implement unit, a flat step); `None` when the
    branch has no run, so there is nothing to judge.

    Fails closed: a cursor fr cannot read (its branch unknown), or a run whose shape fr
    cannot resolve, refuses naming it and the cause, never skipped as owning nothing."""
    from fr.run.adopt import AdoptError
    from fr.run.evidence.target import review_target
    from fr.run.steps import item_phase, resolve_manifest_for_state
    from fr.run.units import unit_states
    from fr.workflow.model import WorkflowError

    runs, unreadable = runs_on_branch(repo_root)
    for path, cause in unreadable:
        raise _refused(
            f"refused: the run cursor {path.name} cannot be read ({cause}), so fr cannot tell "
            "which review owns a reviewer's id. Fix or archive it, then run this again."
        )
    if not runs:
        return None
    targets: list[EvidenceTarget | None] = []
    for state in runs:
        try:
            manifest = resolve_manifest_for_state(repo_root, state)
        except (RunStateError, WorkflowError, AdoptError) as e:
            raise _refused(
                f"refused: run {state.run}'s shape {state.workflow!r} cannot be resolved "
                f"({e}), so fr cannot tell which review owns a reviewer's id."
            ) from e
        for step in manifest.steps:
            record = state.steps.get(step.id)
            if record is None:
                continue
            if not step.steps:
                if record.state == "running":
                    targets.append(review_target(step, None))
                continue
            members = {m.id: m for m in step.steps}
            for key, unit in unit_states(record).items():
                item, _, member_id = key.rpartition("/")
                member = members.get(member_id)
                if unit == "running" and member is not None:
                    targets.append(review_target(member, item_phase(item)))
    return targets
