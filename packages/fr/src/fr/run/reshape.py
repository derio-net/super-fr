"""Reshape a drifted run cursor onto the current step list (spec
2026-10-05-run-upgrade-midflight §A).

A run's cursor is a position in a step list recorded at `fr run start`. When
the shipped shape later gains or loses a step, every command refuses the
cursor. `reshape` is the pure rewrite that moves a cursor onto the new list
when that loses nothing the run recorded, and refuses (`ReshapeError`) when it
would.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from fr.run.liveness import open_attempts
from fr.run.model import (
    RunState,
    RunStateError,
    ShapeHistory,
    StepRecord,
    current_run_schema_version,
    workflow_schema,
)
from fr.run.solo import check_target, require_owned
from fr.settings import SettingsError
from fr.workflow.artifacts import RECORD_EMIT_TOKENS, REPO_TRACKED_ARTIFACTS
from fr.workflow.check import check_workflow
from fr.workflow.model import Step, WorkflowManifest
from fr.workflow.resolve import recorded_workflow, resolve_workflow


class ReshapeError(Exception):
    """A reshape the rules refuse; nothing is written."""


def diff_ids(recorded: Iterable[str], current: Iterable[str]) -> tuple[list[str], list[str]]:
    """`(added, removed)`, each sorted: ids in `current` only / in `recorded` only."""
    rec, cur = set(recorded), set(current)
    return sorted(cur - rec), sorted(rec - cur)


def _holds_something(record: StepRecord) -> bool:
    """A record the new shape could not represent if it vanished: any unit, a
    cleared gate, who cleared it, or an emitted artifact. Lifecycle is not the
    test — a `pending` record can hold all four."""
    return (
        record.state != "pending"
        or record.at is not None
        or record.exit is not None
        or record.stdout is not None
        or bool(record.units)
        or record.gate is not None
        or (record.answered_by is not None or bool(record.emitted))
    )


def _require_unmerged(root: Path, state: RunState) -> None:
    """A delivered fix reopens only while its PR has not merged (gh#2174). Unknown refuses."""
    from fr.artifacts.paths import outside_repo
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS
    from fr.placement.ledger import own_merged
    from fr.placement.merged import NO_FORGE, forge_for

    unreadable: tuple[type[Exception], ...] = (
        SettingsError,
        UnsupportedForgeOperation,
        *FORGE_ERRORS,
    )
    try:
        if outside_repo(root) is not None:
            merged = own_merged(root) is not None
        else:  # `own_merged` answers nothing under `repo`
            forge, why = forge_for(root)
            if forge is None and why != NO_FORGE:
                raise ReshapeError(f"cannot tell whether the fix has merged: the forge was {why}")
            merged = forge is not None and bool(forge.merged_prs(state.branch))
    except unreadable as exc:
        raise ReshapeError(f"cannot tell whether the fix has merged: {exc}") from exc
    if merged:
        raise ReshapeError("the fix has merged; its delivery is final")


def reshape_current(root: Path, state: RunState, *, reopen_debug: bool) -> RunState:
    target = resolve_workflow(state.workflow.partition("@")[0], root)
    if errors := check_workflow(target, root):
        raise ReshapeError(f"invalid target: {errors[0]}")
    source = None
    if (workflow_schema(state) == 1 and target.schema_version == 2) or reopen_debug:
        source = recorded_workflow(state.workflow, root)
        if errors := check_workflow(source, root):
            raise ReshapeError(f"invalid source: {errors[0]}")
    if reopen_debug and state.steps[state.cursor].state == "done":
        _require_unmerged(root, state)
    result = reshape(state, target, source=source, reopen_debug=reopen_debug)
    if source:
        required: set[str] = set()
        for step in source.steps:
            record = state.steps[step.id]
            required.update(step.needs)
            if record.state == "done":
                required.update(step.emits)
            required.update(record.emitted or {})
            if step.id == state.cursor:
                break
        owned = required & REPO_TRACKED_ARTIFACTS
        if owned:
            require_owned(root, state, "reshape", tuple(sorted(owned)))
    return result


def _compatible(before: Step, after: Step, *, completed: bool) -> None:
    """A target step may need more than its source (an input it declares is checked when the
    step is dispatched) and may declare a record section the completed work never wrote (a
    later step that needs it refuses until it is recorded), never less or another output."""
    if (
        before.kind != after.kind
        or before.for_each != after.for_each
        or not set(before.needs) <= set(after.needs)
        or before.gate != after.gate
        or not set(before.emits) <= set(after.emits)
        or not set(before.evidence) <= set(after.evidence)
        or [m.id for m in before.steps] != [m.id for m in after.steps]
    ):
        raise ReshapeError(
            f"{before.id}: incompatible inputs, outputs, gates, evidence or iteration"
        )
    outputs = tuple(e for e in after.emits if e in before.emits or e not in RECORD_EMIT_TOKENS)
    if completed and (
        before.emits != outputs
        or before.evidence != after.evidence
        or not before.steps
        and (
            before.skills != after.skills
            or before.agent != after.agent
            or before.tier != after.tier
            or before.run != after.run
        )
    ):
        raise ReshapeError(f"{before.id}: completed work cannot prove changed execution terms")
    for old, new in zip(before.steps, after.steps, strict=True):
        _compatible(old, new, completed=completed)


def _transition(
    state: RunState, source: WorkflowManifest, target: WorkflowManifest, reopen: bool
) -> RunState:
    if (
        state.workflow != f"{source.workflow}@{source.schema_version}"
        or source.workflow != target.workflow
        or target.schema_version != 2
        or source.unit != target.unit
        or source.requires != target.requires
        or source.verification != target.verification
        or list(state.steps) != [s.id for s in source.steps]
        or state.cursor not in state.steps
    ):
        raise ReshapeError("incompatible source or target; restore the recorded workflow")
    debug = source.workflow == "fr-debugging"
    if reopen and (not debug or source.schema_version != 2):
        from fr.run.followup import DEBUG

        raise ReshapeError(f"--reopen-debug requires {DEBUG}")
    if debug and (
        list(state.steps) != ["debug", "review", "deliver"]
        or [step.id for step in target.steps] != list(state.steps)
        or (state.steps["deliver"].state == "done" and not reopen)
    ):
        raise ReshapeError("only an undelivered three-step debug fix can be reopened")
    restart = debug and state.steps["debug"].state == "done"
    if reopen and not restart:
        raise ReshapeError("debug is not complete; finish the declaration in the current step")
    cursor_index = list(state.steps).index(state.cursor)
    new_ids = [s.id for s in target.steps]
    if new_ids[: cursor_index + 1] != list(state.steps)[: cursor_index + 1]:
        raise ReshapeError("target does not preserve the completed prefix and cursor")
    by_id = {s.id: s for s in target.steps}
    for i, old in enumerate(source.steps):
        record = state.steps[old.id]
        if i < cursor_index and record.state != "done":
            raise ReshapeError(f"{old.id}: incomplete prefix")
        if record.members != ([m.id for m in old.steps] or None):
            raise ReshapeError(f"{old.id}: source members have drifted")
        if old.id not in by_id:
            if old.gate or old.evidence or old.steps or _holds_something(record):
                raise ReshapeError(f"{old.id}: cannot remove obligations or work")
            continue
        _compatible(old, by_id[old.id], completed=not restart and _holds_something(record))
    from fr.run.tickets import execution

    previous = ShapeHistory(workflow=state.workflow, cursor=state.cursor, steps=state.steps)
    changed = state.model_copy(
        update={
            "workflow": f"{target.workflow}@2",
            "execution": execution(target),
            "schema_version": current_run_schema_version(),
            "reshape_history": (*(state.reshape_history or ()), previous),
        }
    )
    if restart:
        if not (state.steps["debug"].emitted or {}).get("debug"):
            raise ReshapeError("no owned debug journal to reopen")
        steps = {s.id: StepRecord(state="pending") for s in target.steps}
        steps["debug"] = StepRecord(state="pending", emitted=state.steps["debug"].emitted)
        return changed.model_copy(
            update={"cursor": "debug", "steps": steps, "declaration_only": True}
        )
    return reshape(changed, target)


def reshape(
    state: RunState,
    manifest: WorkflowManifest,
    *,
    source: WorkflowManifest | None = None,
    reopen_debug: bool = False,
) -> RunState:
    """`state` rewritten onto `manifest`'s step list, or `ReshapeError`.

    Rules in order; the first that fails refuses (spec §A).
    """
    name, _, recorded_schema = state.workflow.partition("@")
    if state.stop_after:
        try:
            check_target(manifest, state.stop_after)
        except RunStateError as exc:
            raise ReshapeError(str(exc)) from exc
    if open_attempts(state):
        raise ReshapeError("open attempt: reconcile or abandon it before reshaping")
    if manifest.workflow != name:
        raise ReshapeError("a reshape cannot rename the workflow")
    if source and (source.schema_version != manifest.schema_version or reopen_debug):
        return _transition(state, source, manifest, reopen_debug)
    if recorded_schema and str(manifest.schema_version) != recorded_schema:
        raise ReshapeError(
            f"run {state.run!r} was started against {state.workflow!r}, but {name!r} "
            f"now declares schema {manifest.schema_version}. A schema change alters the "
            "step grammar itself; reshaping across it is not a list edit. Rebuild the "
            "cursor from disk instead: `fr run adopt <plan-dir> --supersede`."
        )

    order = [s.id for s in manifest.steps]
    added, removed = diff_ids(state.steps, order)

    for step_id in removed:
        if step_id == state.cursor:
            raise ReshapeError(
                f"step {step_id!r} was removed from {name!r} but is this run's cursor; "
                "the position it names no longer exists. Use `fr run adopt --supersede`."
            )
        if _holds_something(state.steps[step_id]):
            raise ReshapeError(
                f"step {step_id!r} was removed from {name!r} but this run recorded "
                "something on it (a unit, a cleared gate, who answered it, or an "
                "emitted artifact) that the new shape cannot represent. "
                "Use `fr run adopt --supersede`."
            )

    cursor_at = order.index(state.cursor) if state.cursor in order else -1
    if [sid for sid in state.steps if sid in order] != [sid for sid in order if sid in state.steps]:
        raise ReshapeError("cannot reorder existing steps around the cursor")
    for step_id in added:
        if order.index(step_id) <= cursor_at:
            raise ReshapeError(
                f"step {step_id!r} was added to {name!r} at or behind this run's cursor "
                f"({state.cursor!r}); the cursor only moves forward, so it would never "
                "run. Use `fr run adopt <plan-dir> --supersede` to rebuild from disk."
            )

    steps: dict[str, StepRecord] = {}
    for step in manifest.steps:
        if step.id in added:
            steps[step.id] = StepRecord(state="pending", members=[m.id for m in step.steps] or None)
            continue
        record = state.steps[step.id]
        members = [m.id for m in step.steps]
        if (record.members or []) != members:
            if record.units:
                raise ReshapeError(
                    f"step {step.id!r} members changed ({record.members} -> {members}) but "
                    "it holds units keyed on the old member ids. "
                    "Use `fr run adopt --supersede`."
                )
            record = record.model_copy(update={"members": members or None})
        steps[step.id] = record

    if steps == state.steps and list(state.steps) == order:
        return state
    from fr.run.tickets import execution

    return state.model_copy(update={"steps": steps, "execution": execution(manifest)})
