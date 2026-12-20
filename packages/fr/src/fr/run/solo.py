"""Standalone selection and the durable stop at a successful boundary."""

from pathlib import Path

from fr.artifacts.layout import held_here, layout_for
from fr.run import units
from fr.run.liveness import gate_pending, open_attempts
from fr.run.model import Handoff, RunState, RunStateError, StopAfter
from fr.workflow.model import Step, WorkflowManifest

DOCUMENT_REVIEWS = frozenset({"spec-review", "spec-plan-review", "plan-review"})


def selector(step: str | None, phase: int | None, member: str | None) -> StopAfter | None:
    if (member is None) != (phase is None) or (phase is not None and (not step or phase < 1)):
        raise RunStateError(
            "use --stop-phase <positive n> and --stop-member together with --stop-after"
        )
    if step is None:
        return None
    if not step.strip() or (member is not None and not member.strip()):
        raise RunStateError("a stop must name a nonblank step and member")
    return StopAfter(step=step, phase=phase, member=member)


def check_target(shape: WorkflowManifest, stop: StopAfter) -> Step:
    step = next((s for s in shape.steps if s.id == stop.step), None)
    if step is None:
        raise RunStateError(
            f"--stop-after {stop.step!r} is not a top-level step of {shape.workflow}"
        )
    if stop.member is not None and not any(m.id == stop.member for m in step.steps):
        raise RunStateError(f"{stop.member!r} is not a member of {step.id!r}")
    return step


def require_inputs(root: Path, state: RunState, step: Step) -> None:
    """An entry selector is not permission to reconstruct absent inputs."""
    required = {
        "spec-review": ("spec",),
        "plan": ("spec",),
        "spec-plan-review": ("spec", "plan"),
        "plan-review": ("plan", "spec"),
        "review": ("debug",),
    }.get(step.id)
    if not required or state.workflow.partition("@")[0] not in {
        "fr-goal",
        "fr-goal-light",
        "fr-debugging",
    }:
        return
    require_owned(root, state, step.id, required)


def require_owned(root: Path, state: RunState, context: str, required: tuple[str, ...]) -> None:
    """A retained artifact must still resolve to exactly one live input of this feature."""
    layout = layout_for(root, read_only=True)
    for name in required:
        refs = {r.emitted[name] for r in state.steps.values() if r.emitted and name in r.emitted}
        if len(refs) != 1:
            raise RunStateError(f"{context} needs one unambiguous emitted {name}")
        path = layout.emitted(next(iter(refs)))
        kind = "journal-debug" if name == "debug" else name
        if path.is_symlink() or path.resolve() not in held_here(layout, kind).values():
            raise RunStateError(f"{context}: missing or unowned {name}")


def check_member_stop(
    root: Path, state: RunState, group: Step, agentic: list[int], stop: StopAfter | None
) -> None:
    """Check selection against the plan in force on every entry and return."""
    if stop is None or stop.step != group.id or stop.member is None:
        return
    if stop.phase not in agentic:
        raise RunStateError(f"phase {stop.phase} is not an agentic phase in the emitted plan")
    member = next((child for child in group.steps if child.id == stop.member), None)
    if member is None:
        raise RunStateError(f"{stop.member} is no longer a member of {group.id}")
    key = f"phase/{stop.phase}/{stop.member}"
    if units.unit_state(state.steps[group.id], key) == "done":
        raise RunStateError(f"{key} is already done")
    if stop.member == "review-phase":
        from fr.workflow.artifacts import REPO_TRACKED_ARTIFACTS

        required = REPO_TRACKED_ARTIFACTS.intersection((*group.needs, *member.needs))
        if required:
            require_owned(root, state, key, tuple(sorted(required)))


def select(
    root: Path,
    shape: WorkflowManifest,
    state: RunState,
    stop: StopAfter | None,
    *,
    resume: bool = False,
    entering: bool = False,
) -> RunState:
    """Set controls before any effect. A refusal never consumes the previous pause."""
    from fr.run.steps import expected_group_items, group_phases

    if resume and not state.paused:
        raise RunStateError("--continue requires a paused run")
    if state.paused and not resume:
        raise RunStateError(pause_message(state))
    if open_attempts(state):
        raise RunStateError("reconcile the current attempt before selecting a stop")
    if not resume and state.stop_after and stop != state.stop_after:
        raise RunStateError(f"a stop is already set at {state.stop_after.step}")
    if stop is not None:
        step = check_target(shape, stop)
        ids = [s.id for s in shape.steps]
        record = state.steps[stop.step]
        if ids.index(stop.step) < ids.index(state.cursor) or record.state == "done":
            raise RunStateError(f"{stop.step}: stop is already behind the cursor")
        if entering and (stop.step in DOCUMENT_REVIEWS or stop.step == "review"):
            if state.cursor != stop.step:
                raise RunStateError(f"{stop.step}: review is not next; cursor is {state.cursor}")
            require_inputs(root, state, step)
        if stop.member is not None:
            agentic, _ = group_phases(root, state)
            check_member_stop(root, state, step, agentic, stop)
            if stop.member == "review-phase":
                key = f"phase/{stop.phase}/{stop.member}"
                statuses = units.unit_states(record)
                next_key = next(
                    (k for k in expected_group_items(step, agentic) if statuses.get(k) != "done"),
                    None,
                )
                if state.cursor != step.id or key != next_key:
                    raise RunStateError(
                        f"{key}: review is not next; prerequisite work is still owed"
                    )
    return state.model_copy(
        update={
            "stop_after": stop,
            "paused": None,
            "handoff": state.handoff if shape.coordinator else None,
        }
    )


def boundary(
    state: RunState,
    shape: WorkflowManifest,
    step: str,
    *,
    member: str | None = None,
    phase: int | None = None,
    next_unit: str | None = None,
) -> RunState:
    """Called on the successor, before saving it. The group has no separate attempt."""
    stop = state.stop_after
    hit = (
        stop is not None
        and step == stop.step
        and (
            (stop.member is None and state.steps[step].state == "done")
            or (stop.member is not None and stop.member == member and stop.phase == phase)
        )
    )
    if not hit and shape.coordinator is None:
        return state
    current = next(s for s in shape.steps if s.id == state.cursor)
    record = state.steps[state.cursor]
    complete = record.state == "done" and current.id == shape.steps[-1].id
    result = f"{step} phase/{phase} {member}" if member else step
    from fr.run.ticket_inputs import digest

    handoff = Handoff(
        result=f"{result}: done",
        coordinator=shape.coordinator,
        artifacts=tuple(
            f"run:{state.run}#{digest((producer, kind, value))}"
            for producer, item in state.steps.items()
            for kind, value in (item.emitted or {}).items()
        ),
        open_decisions=(f"run:{state.run}#{state.cursor}",)
        if gate_pending(current, record)
        else (),
        next_action="complete" if complete else next_unit or state.cursor,
    )
    return state.model_copy(
        update={
            "handoff": handoff,
            "paused": True if hit and not complete else None,
            "stop_after": None if hit and complete else stop,
        }
    )


def pause_message(state: RunState) -> str:
    return (
        f"run {state.run} paused before {state.cursor}; "
        f"resume with fr run advance {state.run} --continue"
    )


def handoff_text(state: RunState) -> str:
    lines = [pause_message(state)] if state.paused else []
    if note := state.handoff:
        if coordinator := note.coordinator:
            lines.append(f"Coordinator: {coordinator.station} — {coordinator.reason}")
        lines.extend(
            [
                note.result,
                f"Artifacts: {', '.join(note.artifacts) or 'none'}",
                f"Open decisions: {', '.join(note.open_decisions) or 'none'}",
                f"Next: {note.next_action}",
            ]
        )
    return "\n".join(lines)
