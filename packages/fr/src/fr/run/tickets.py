"""One solo decision for status, pickup, dispatch and return. Never execute a snapshot."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fr.git import GitUnavailableError
from fr.run import liveness, solo, steps, units
from fr.run.adopt import AdoptError
from fr.run.brief import dispatch_tier, effective_tier
from fr.run.model import Attempt, RunState, RunStateError, Ticket, dump_run_state, load_run_state
from fr.run.ticket_inputs import Inputs, collect
from fr.run.ticket_inputs import digest as digest
from fr.settings import SettingsError
from fr.workflow.artifacts import IMPLIED_INPUTS_BY_UNIT
from fr.workflow.model import Step, WorkflowError, WorkflowManifest


def execution(shape: WorkflowManifest) -> dict[str, str]:
    """Store field fingerprints, not executable configuration or copies of prose."""
    fields = shape.model_dump(mode="json", exclude={"steps", "description"})
    fields["order"] = [(s.id, s.for_each, [m.id for m in s.steps]) for s in shape.steps]
    for i, group in enumerate(shape.steps):
        for j, member in enumerate((group, *group.steps)):
            prefix = f"{i}.{j}."
            for name, value in member.model_dump(exclude={"steps", "skill", "station"}).items():
                fields[prefix + name] = value
            fields[prefix + "skills"] = member.skills
            fields[prefix + "station"] = member.role
    return {name: digest(value) for name, value in fields.items()}


def cursor_digest(state: RunState) -> str:
    return digest(dump_run_state(state))


def replace(state: RunState, key: str, attempt: Attempt) -> RunState:
    record = units.with_last_attempt_replaced(state.steps[state.cursor], key, attempt)
    return steps.with_step(state, state.cursor, record)


def sealed(state: RunState, key: str, attempt: Attempt, ticket: Ticket) -> RunState:
    """The seal covers the full issued cursor, including the preceding transition."""
    blank = ticket.model_copy(update={"revision": ""})
    unsigned = replace(state, key, attempt.model_copy(update={"ticket": blank}))
    signed = blank.model_copy(update={"revision": cursor_digest(unsigned)})
    return replace(state, key, attempt.model_copy(update={"ticket": signed}))


def verify_cursor(root: Path, state: RunState, key: str, attempt: Attempt) -> Ticket:
    ticket = attempt.ticket
    if not ticket or ticket.receipt or sealed(state, key, attempt, ticket) != state:
        raise RunStateError("cursor differs from the issued revision or its validated transitions")
    verify_disk(root, state)
    return ticket


def verify_disk(root: Path, state: RunState) -> None:
    from fr.artifacts.layout import layout_for

    path = layout_for(root, read_only=True).path("run", state.run)
    if path.read_bytes() != dump_run_state(state).encode():
        raise RunStateError("cursor bytes changed outside this attempt")


def before_advance(root: Path, state: RunState, shape: WorkflowManifest, redispatch: bool) -> None:
    if state.missing_capability:
        raise RunStateError(f"{state.missing_capability}; retry with --available once restored")
    for owner, key, active in liveness.open_attempts(state):
        if not active.ticket:
            continue
        if owner != state.cursor:
            raise RunStateError(f"reconcile {owner} before dispatch")
        issued = verify_cursor(root, state, key, active)
        if issued.effect == "command":
            raise RunStateError("uncertain command effect; inspect before recovery")
        if not redispatch:
            decision = decide(root, state, shape)
            if decision.terms["wake"] == "restore or abandon":
                raise RunStateError(", ".join(decision.terms["blockers"]) + "; restore or abandon")


def public(value: Any) -> Any:
    """Only projected metadata, never a path, credential, transcript or rendered command."""
    if isinstance(value, dict):
        return {public(k): public(v) for k, v in value.items()}
    if isinstance(value, list):
        return [public(item) for item in value]
    if not isinstance(value, str):
        return value
    from fr.reason_text import safe_reason

    if any(
        part.startswith(("/", "~/", "\\\\")) or ":/" in part or ":\\" in part
        for part in value.split()
    ):
        return "<private>"
    return safe_reason(value, limit=len(value) + 1)


@dataclass(frozen=True)
class Decision:
    owner: Step
    step: Step
    key: str
    item: str | None
    inputs: Inputs
    execution: dict[str, str]
    changes: tuple[str, ...]
    terms: dict[str, Any]

    def issue(self, state: RunState, previous: RunState) -> RunState:
        if previous.missing_capability or "order" in self.changes:
            raise RunStateError(
                previous.missing_capability or "workflow order changed; reshape before dispatch"
            )
        attempt = units.open_attempt(state.steps[self.owner.id], self.key)
        assert attempt is not None
        if self.terms["blockers"] and self.terms["wake"] not in {
            "operator response",
            "return or abandon",
            "restore or abandon",
        }:
            raise RunStateError(", ".join(self.terms["blockers"]))
        if self.inputs.problems:
            raise RunStateError(", ".join(self.inputs.problems))
        if state.workflow.endswith("@2"):
            owner = state.steps[self.owner.id]
            fresh = units.retire_failed_evidence(owner, self.key)
            if owner is not fresh:
                state = steps.with_step(state, self.owner.id, fresh)
        predecessor = cursor_digest(previous)
        number = units.next_attempt_number(previous, self.owner.id, self.key)
        contract = digest(self.execution)
        ticket = Ticket(
            id=digest(
                (
                    self.inputs.repo,
                    self.inputs.feature,
                    state.run,
                    self.owner.id,
                    self.key,
                    number,
                    predecessor,
                    contract,
                )
            ),
            number=number,
            contract=contract,
            space=self.inputs.layout.placement,
            repo=self.inputs.repo,
            feature=self.inputs.feature,
            references=self.inputs.references(),
            station=self.step.role,
            effect="gate"
            if liveness.gate_pending(self.owner, previous.steps[self.owner.id])
            else "command"
            if self.step.kind == "cli"
            else "agent",
            inputs=self.inputs.revisions,
            product_head=self.inputs.head,
            code_tree=self.inputs.tree,
            predecessor=predecessor,
            changes=self.changes,
            revision="",
        )
        return sealed(
            state.model_copy(update={"execution": self.execution}), self.key, attempt, ticket
        )


def next_unit(root: Path, state: RunState, owner: Step) -> tuple[Step, str, str | None]:
    if not owner.iterates:
        return owner, liveness.flat_unit_key(owner.id), None
    phases, _ = steps.group_phases(root, state)
    solo.check_member_stop(root, state, owner, phases, state.stop_after)
    expected_keys = steps.expected_group_items(owner, phases)
    record = state.steps[owner.id]
    active = next((k for k in expected_keys if units.unit_state(record, k) == "running"), None)
    key = active or next((k for k in expected_keys if units.unit_state(record, k) != "done"), None)
    if key is None:
        return owner, "", None  # structural completion has no dispatch
    item, member = steps.phase_member(owner, key)
    return member, key, item


def decide(
    root: Path, state: RunState, shape: WorkflowManifest, *, remote: bool = False
) -> Decision:
    owner = steps.step_by_id(shape, state.cursor)
    record = state.steps[owner.id]
    step, key, item = next_unit(root, state, owner)
    requirements = tuple(
        dict.fromkeys((*owner.needs, *step.needs, *(("plan",) if owner.iterates else ())))
    )
    # Legacy spec and phase shapes receive their implied inputs from a runner,
    # not from a producing step. They have no cursor blob to authenticate.
    external = IMPLIED_INPUTS_BY_UNIT[shape.unit] if shape.schema_version == 1 else ()
    supplied = tuple(
        name
        for name in requirements
        if name in external and not any(name in (rec.emitted or {}) for rec in state.steps.values())
    )
    inputs = collect(root, state, tuple(n for n in requirements if n not in supplied))
    fields = execution(shape)
    old = state.execution or fields
    changes = tuple(sorted(k for k in old.keys() | fields.keys() if old.get(k) != fields.get(k)))
    running = (units.unit_state(record, key) if item else record.state) == "running"
    held = liveness.hold_on(record, key, running=running)
    attempt = held.holder if held else None
    ticket = attempt.ticket if attempt else None
    blockers = list(inputs.problems)
    if state.missing_capability:
        blockers.append(state.missing_capability)
    if "order" in changes:
        blockers.append("workflow order changed; reshape before dispatch")
    review = step.role == "reviewer" or "reviewer" in step.evidence
    action = (
        "engine"
        if step.kind == "cli" or not key
        else "dispatch"
        if step.agent or review
        else "driver"
    )
    executor = action
    wake = None
    phase = steps.item_phase(item) if item else None
    tier = effective_tier(step, owner)
    if phase:
        tier = dispatch_tier(root, state, tier, phase)
    contract = digest(fields)
    if ticket and attempt:
        try:
            verify_cursor(root, state, key, attempt)
        except RunStateError:
            blockers.append("unexpected cursor revision")
        if ticket.contract != contract:
            blockers.append("changed contract: " + ", ".join(changes))
        if not inputs.same_source(ticket) or ticket.inputs != inputs.revisions:
            blockers.append("changed inputs")
    if blockers:
        wake = "restore or abandon" if ticket else "repair"
    elif state.paused:
        blockers.append("paused")
        wake = "explicit continue"
    elif record.state == "done" and owner.id == shape.steps[-1].id:
        action = "complete"
    elif liveness.gate_pending(owner, record):
        blockers.append(owner.id)
        wake = "operator response"
    elif held:
        blockers.append(key)
        wake = "inspect command effect" if step.kind == "cli" else "return or abandon"
    if blockers:
        action = "wait"
    terms = {
        "version": 1,
        "space": inputs.layout.placement,
        "repo": inputs.repo,
        "feature": inputs.feature,
        "run": state.run,
        "workflow": state.workflow,
        "branch": state.branch,
        "step": step.id,
        "owner": owner.id,
        "key": key or None,
        "item": item,
        "attempt": ticket.number
        if ticket
        else (
            units.next_attempt_number(state, owner.id, key)
            if key and not held and action != "complete"
            else None
        ),
        "ticket": ticket.id if ticket else None,
        "revision": ticket.revision if ticket else cursor_digest(state),
        "contract": ticket.contract if ticket else contract,
        "changes": list(changes),
        **step.staffing_brief(),
        "kind": step.kind,
        "agent": step.agent,
        "tier": tier,
        "skills": list(step.skills),
        "requires": list(shape.requires),
        "gate": owner.gate,
        "coordinator": shape.coordinator.model_dump() if shape.coordinator else None,
        "handoff": state.handoff.model_dump(mode="json") if state.handoff else None,
        "prerequisites": list(requirements),
        "inputs": ticket.inputs if ticket else inputs.revisions,
        "references": ticket.references if ticket else inputs.references(),
        "emits": list(step.emits or owner.emits),
        "evidence": list(step.evidence),
        "product_head": ticket.product_head if ticket else inputs.head,
        "code_tree": ticket.code_tree if ticket else inputs.tree,
        "action": action,
        "executor": executor,
        "blockers": blockers,
        "wake": wake,
        "issued_changes": list(ticket.changes) if ticket else [],
    }
    if ticket:
        terms.update(
            station=ticket.station, space=ticket.space, repo=ticket.repo, feature=ticket.feature
        )
    if remote:
        terms.update(inputs.publication(root, state))
        if blockers or supplied:
            terms["remote_ready"] = False
        if supplied:
            terms["publication"] = "external inputs: " + ", ".join(supplied)
    return Decision(owner, step, key, item, inputs, fields, changes, terms)


def capability(
    root: Path,
    state: RunState,
    shape: WorkflowManifest,
    missing: str | None,
    no_dispatch: bool,
    available: bool,
) -> RunState:
    if available:
        if missing or no_dispatch or not state.missing_capability:
            raise RunStateError("--available clears an existing capability hold only")
        return state.model_copy(update={"missing_capability": None})
    decision = decide(root, state, shape)
    if decision.terms["ticket"] or state.paused:
        raise RunStateError("report missing capabilities before dispatch")
    if missing is not None:
        if no_dispatch or missing not in decision.step.skills:
            raise RunStateError("name exactly one required skill")
        reason = f"missing skill: {missing}"
    elif no_dispatch and decision.terms["executor"] == "dispatch":
        reason = f"dispatch unavailable: {decision.step.agent or decision.step.role}"
    else:
        raise RunStateError("this unit does not require dispatch")
    return state.model_copy(update={"missing_capability": reason})


def start_command(root: Path, state: RunState, shape: WorkflowManifest, now: str) -> RunState:
    decision = decide(root, state, shape)
    record = state.steps[state.cursor]
    if units.open_attempt(record, decision.key):
        raise RunStateError("uncertain command effect; inspect before recovery")
    started = record.model_copy(update={"state": "running", "at": now})
    updated = units.with_attempt_appended(started, decision.key, Attempt(dispatched=now))
    return decision.issue(steps.with_step(state, state.cursor, updated), state)


def project(root: Path, run: str) -> dict[str, Any]:
    try:
        state = load_run_state(root, run, read_only=True)
        manifest = steps.resolve_manifest_for_state(root, state)
        terms = decide(root, state, manifest, remote=True).terms
        return {k: public(v) for k, v in terms.items()}
    except (
        OSError,
        ValueError,
        SettingsError,
        GitUnavailableError,
        RunStateError,
        AdoptError,
        WorkflowError,
    ) as error:
        raise RunStateError(
            f"{run}: unreadable cursor, placement, workflow or plan input; repair before dispatch"
        ) from error
