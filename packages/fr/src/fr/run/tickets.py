"""One solo decision for status, pickup, dispatch and return. Never execute a snapshot."""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import chain
from pathlib import Path
from types import UnionType
from typing import Any, Literal

from fr.git import GitUnavailableError
from fr.run import liveness, solo, steps, units
from fr.run.adopt import AdoptError
from fr.run.brief import dispatch_tier, effective_tier, manual_placement_errors
from fr.run.model import (
    Attempt,
    RunState,
    RunStateError,
    Ticket,
    dump_run_state,
    workflow_schema,
)
from fr.run.ticket_inputs import Drift, Inputs, cause, collect
from fr.run.ticket_inputs import digest as digest
from fr.run.ticket_source import TicketSource, checkout
from fr.settings import SettingsError
from fr.workflow.artifacts import IMPLIED_INPUTS_BY_UNIT
from fr.workflow.model import Step, WorkflowError, WorkflowManifest

# A unit's `wake`: the observable condition it waits for, part of the projected unit. Control
# flow compares these names, never the text of a blocker.
WAKE_RESTORE = "restore or abandon"
"""The held unit's inputs, contract, cursor or code moved since it was issued."""
WAKE_REPAIR = "repair"
"""Nothing is held, and an input, capability or selection must be repaired before issue."""
WAKE_CONTINUE = "explicit continue"
WAKE_OPERATOR = "operator response"
WAKE_INSPECT = "inspect command effect"
WAKE_RETURN = "return or abandon"
WAKE_CHECK = "fix check"
"""The held review's pending fix check covers the code as it stands (`fr.run.fix_check`)."""
WAKE_REPAIR_PLAN = "repair plan"
WAKE_PUBLICATION = "publication"
ISSUABLE_WAKES = frozenset({WAKE_OPERATOR, WAKE_RETURN, WAKE_RESTORE, WAKE_CHECK})
"""The waits a new attempt may still be issued over: each names the held unit itself."""
INELIGIBLE = "held phase no longer eligible"
_TERMS: dict[str, type | UnionType] = {
    "step": str,
    "kind": str,
    "agent": str | None,
    "tier": str | None,
    "skills": list,
    "requires": list,
    "gate": str | None,
    "coordinator": dict | None,
    "prerequisites": list,
    "emits": list,
    "evidence": list,
    "executor": str,
    "station_defaulted": bool,
}
"""What of a unit its ticket keeps as `terms`, and the type of each; a list or a mapping holds
text alone."""


def sound_terms(terms: dict[str, Any]) -> bool:
    """Whether *terms*, read from a cursor anyone may have written, can be read as a ticket's:
    no name but those fr issues, each with a value of the type fr gives it, and the two every
    ticket is judged by."""
    return {"step", "evidence"} <= terms.keys() <= _TERMS.keys() and all(
        isinstance(value, _TERMS[name]) and all(isinstance(part, str) for part in _parts(value))
        for name, value in terms.items()
    )


def _parts(value: object) -> Iterable[object]:
    if isinstance(value, dict):
        return chain(value, value.values())
    return value if isinstance(value, list) else ()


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


def ticket_id(
    repo: str,
    feature: str,
    run: str,
    owner: str,
    key: str,
    number: int,
    predecessor: str,
    contract: str,
) -> str:
    """The issued identity, also checkable on a completed unit in another checkout."""
    return digest((repo, feature, run, owner, key, number, predecessor, contract))


SEALED_STAMP = 14
"""The `schema_version` every seal is computed under, whatever the cursor's own stamp: the
version tickets first appeared in. A stamp-only migration moves the stamp and nothing a
held ticket was issued over, so the seal of a review held across it still verifies (spec
2026-12-batch-review-convergence R18)."""


def cursor_digest(state: RunState) -> str:
    return digest(dump_run_state(state.model_copy(update={"schema_version": SEALED_STAMP})))


def replace(state: RunState, key: str, attempt: Attempt) -> RunState:
    record = units.with_last_attempt_replaced(state.steps[state.cursor], key, attempt)
    return steps.with_step(state, state.cursor, record)


def sealed(state: RunState, key: str, attempt: Attempt, ticket: Ticket) -> RunState:
    """The seal covers the full issued cursor, including the preceding transition."""
    blank = ticket.model_copy(update={"revision": ""})
    unsigned = replace(state, key, attempt.model_copy(update={"ticket": blank}))
    signed = blank.model_copy(update={"revision": cursor_digest(unsigned)})
    return replace(state, key, attempt.model_copy(update={"ticket": signed}))


def verify_cursor(source: TicketSource, state: RunState, key: str, attempt: Attempt) -> Ticket:
    ticket = attempt.ticket
    if not ticket or ticket.receipt or sealed(state, key, attempt, ticket) != state:
        raise RunStateError("cursor differs from the issued revision or its validated transitions")
    verify_disk(source, state)
    return ticket


def verify_disk(source: TicketSource, state: RunState) -> None:
    path = source.layout.path("run", state.run)
    if path.read_bytes() != dump_run_state(state).encode():
        raise RunStateError("cursor bytes changed outside this attempt")


def before_advance(root: Path, state: RunState, shape: WorkflowManifest, redispatch: bool) -> None:
    if state.missing_capability:
        raise RunStateError(f"{state.missing_capability}; retry with --available once restored")
    from fr.run import fix_check

    source = checkout(root)
    for owner, key, active in liveness.open_attempts(state):
        if not active.ticket:
            continue
        if owner != state.cursor:
            raise RunStateError(f"reconcile {owner} before dispatch")
        issued = verify_cursor(source, state, key, active)
        if issued.effect == "command":
            raise RunStateError("uncertain command effect; inspect before recovery")
        decision = decide(source, state, shape)
        if decision.key != key or decision.ineligible:
            raise RunStateError(f"{key}: {INELIGIBLE}; restore the plan or abandon")
        if redispatch:
            continue
        checking = decision.terms["wake"] == WAKE_CHECK
        only_code = decision.drift.product and len(decision.terms["blockers"]) == 1
        if (checking or only_code) and (lines := fix_check.standing_lines(root, state, os.environ)):
            raise RunStateError("\n".join(lines))
        if decision.stale:
            raise RunStateError(", ".join(decision.terms["blockers"]) + f"; {WAKE_RESTORE}")


def public(value: Any) -> Any:
    """Only projected metadata, never a path, credential, transcript or rendered command."""
    if isinstance(value, dict):
        return {public(k): public(v) for k, v in value.items()}
    if isinstance(value, list):
        return [public(item) for item in value]
    if not isinstance(value, str):
        return value
    import re

    from fr.reason_text import safe_reason

    if re.search(r"(?:^|[^A-Za-z0-9._-])(?:~?/|\\\\)|[A-Za-z]:[\\/]|[\r\n]", value):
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
    drift: Drift
    """How the inputs read now differ from what the held unit was issued over; with nothing
    held, only those that cannot be read."""
    root: Path
    """The checkout the unit was decided from."""
    ineligible: bool = False
    """The held phase is no longer one the plan in force selects."""
    foreign: bool = False
    """The run is delivered (`Inputs.delivered`) and `root` is neither at its feature nor the
    workspace made for its branch, whatever branch that one is on now."""

    @property
    def stale(self) -> bool:
        """The held unit's inputs, contract, cursor or code moved since it was issued."""
        return bool(self.terms["wake"] == WAKE_RESTORE)

    @property
    def unmet(self) -> str | None:
        """Why an input the unit takes is missing, unreadable or changed since its issue; None
        when none is. Neither product code that moved nor the checkout read from (its branch,
        its feature, how its origin is spelled) is an input."""
        inputs = Drift(
            tuple(p for p in self.drift.problems if p not in self.inputs.misplaced),
            self.terms["references"] != self.inputs.references(),
            False,
            self.drift.inputs,
        )
        return inputs.reason() if inputs else None

    def effect(self, previous: RunState) -> Literal["gate", "command", "agent"]:
        """What an issued attempt does: clear a pending gate, run a command, or dispatch."""
        if liveness.gate_pending(self.owner, previous.steps[self.owner.id]):
            return "gate"
        return "command" if self.step.kind == "cli" else "agent"

    def issue(self, state: RunState, previous: RunState) -> RunState:
        if previous.missing_capability or "order" in self.changes:
            raise RunStateError(
                previous.missing_capability or "workflow order changed; reshape before dispatch"
            )
        attempt = units.open_attempt(state.steps[self.owner.id], self.key)
        assert attempt is not None
        if self.terms["blockers"] and self.terms["wake"] not in ISSUABLE_WAKES:
            raise RunStateError(", ".join(self.terms["blockers"]))
        if self.inputs.problems:
            raise RunStateError(", ".join(self.inputs.problems))
        if workflow_schema(state) == 2:
            owner = state.steps[self.owner.id]
            fresh = units.retire_failed_evidence(owner, self.key)
            if owner is not fresh:
                state = steps.with_step(state, self.owner.id, fresh)
        predecessor = cursor_digest(previous)
        number = units.next_attempt_number(previous, self.owner.id, self.key)
        contract = digest(self.execution)
        ticket = Ticket(
            id=ticket_id(
                self.inputs.repo,
                self.inputs.feature,
                state.run,
                self.owner.id,
                self.key,
                number,
                predecessor,
                contract,
            ),
            number=number,
            contract=contract,
            space=self.inputs.layout.placement,
            repo=self.inputs.repo,
            feature=self.inputs.feature,
            references=self.inputs.references(),
            station=self.step.role,
            terms=public({name: self.terms[name] for name in _TERMS}),
            effect=self.effect(previous),
            inputs=self.inputs.revisions,
            product_head=self.inputs.head,
            code_tree=self.inputs.tree,
            predecessor=predecessor,
            changes=self.changes,
            revision="",
        )
        from fr.run import review_lineage
        from fr.run.review_limit import before_issue
        from fr.run.writes import held_texts

        # A review issued again over changed code is a round (spec
        # 2026-12-batch-review-convergence R6): refused here, before anything is written.
        state, extra = before_issue(self.root, state, self.owner.id, self.key, ticket, os.environ)
        if extra:
            ticket = ticket.model_copy(update={"extra_round": extra})
        if held := held_texts():  # findings an abandoned review keeps, written with this issue
            pinned = {n: f.read(held) for n, f in self.inputs.files.items() if f.path in held}
            ticket = ticket.model_copy(update={"inputs": {**ticket.inputs, **pinned}})
        ticket = ticket.model_copy(
            update={"journaled": review_lineage.journaled(self.root, state, self.key, ticket)}
        )
        return sealed(
            state.model_copy(update={"execution": self.execution}), self.key, attempt, ticket
        )


def next_unit(source: TicketSource, state: RunState, owner: Step) -> tuple[Step, str, str | None]:
    if not owner.iterates:
        return owner, liveness.flat_unit_key(owner.id), None
    root, layout = source.root, source.layout
    phases, _ = steps.group_phases(root, state, layout=layout)
    solo.check_member_stop(root, state, owner, phases, state.stop_after, layout=layout)
    expected_keys = steps.expected_group_items(owner, phases)
    record = state.steps[owner.id]
    held = next(
        (k for o, k, a in liveness.open_attempts(state) if o == owner.id and a.ticket), None
    )
    if held:
        item, member = steps.phase_member(owner, held)
        return member, held, item
    active = next((k for k in expected_keys if units.unit_state(record, k) == "running"), None)
    key = active or next((k for k in expected_keys if units.unit_state(record, k) != "done"), None)
    if key is None:
        return owner, "", None  # structural completion has no dispatch
    item, member = steps.phase_member(owner, key)
    return member, key, item


def contract_changes(state: RunState, fields: dict[str, str]) -> tuple[str, ...]:
    """The execution fields (`execution`) that differ from those *state* recorded."""
    old = state.execution or fields
    return tuple(sorted(k for k in old.keys() | fields.keys() if old.get(k) != fields.get(k)))


def _requirements(
    state: RunState, shape: WorkflowManifest, owner: Step, step: Step
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """What the unit takes (its `needs`, and a phase loop's plan), and which of those a legacy
    spec or phase shape receives from its runner rather than a producing step: those have no
    cursor blob to authenticate."""
    requirements = tuple(
        dict.fromkeys((*owner.needs, *step.needs, *(("plan",) if owner.iterates else ())))
    )
    external = IMPLIED_INPUTS_BY_UNIT[shape.unit] if shape.schema_version == 1 else ()
    supplied = tuple(
        name
        for name in requirements
        if name in external and not any(name in (rec.emitted or {}) for rec in state.steps.values())
    )
    return requirements, supplied


def _blockers(
    source: TicketSource,
    state: RunState,
    owner: Step,
    key: str,
    inputs: Inputs,
    attempt: Attempt | None,
    changes: tuple[str, ...],
    contract: str,
    code: str | None,
) -> tuple[list[str], Drift, bool]:
    """Why the unit cannot go on as it stands, in reporting order, how its inputs moved, and
    whether a held phase fell out of the plan in force (`INELIGIBLE`). `code`: what product
    code that moved holds up, if any."""
    record = state.steps[owner.id]
    ticket = attempt.ticket if attempt else None
    root, layout = source.root, source.layout
    blockers = list(inputs.problems)
    drift = inputs.drift(ticket) if ticket else Drift(inputs.problems, False, False, ())
    ineligible = False
    if owner.iterates:
        if (
            ticket
            and "plan" in inputs.revisions
            and not inputs.files["plan"].same(ticket.inputs.get("plan"))
        ):
            phases, _ = steps.group_phases(root, state, layout=layout)
            ineligible = key not in steps.expected_group_items(owner, phases)
            if ineligible:
                blockers.append(INELIGIBLE)
        if record.state != "running" and manual_placement_errors(root, state, layout=layout)[1]:
            blockers.append("mis-placed manual phase")
    if state.stop_after and state.stop_after.step == state.cursor:
        try:
            solo.require_inputs(root, state, owner, layout=layout)
        except RunStateError as error:
            blockers.append(str(error))
    if state.missing_capability:
        blockers.append(state.missing_capability)
    if "order" in changes:
        blockers.append("workflow order changed; reshape before dispatch")
    if ticket and attempt:
        try:
            verify_cursor(source, state, key, attempt)
        except RunStateError as error:
            blockers.append(f"unexpected cursor revision: {cause(error, root)}")
        if ticket.contract != contract:
            blockers.append("changed contract: " + ", ".join(changes))
        if drift.source or drift.inputs:
            blockers.append("changed inputs")
        if code:
            blockers.append(code)
    return blockers, drift, ineligible


def finished(state: RunState, shape: WorkflowManifest) -> bool:
    """Whether the run's last step is done: it has no next unit."""
    return state.cursor == shape.steps[-1].id and state.steps[state.cursor].state == "done"


def _next_action(
    state: RunState,
    shape: WorkflowManifest,
    owner: Step,
    step: Step,
    key: str,
    held: bool,
    issued: bool,
    blockers: list[str],
    checking: str | None,
) -> tuple[str, str, str | None]:
    """`(action, executor, wake)`: who acts on the unit and, while it waits, on what. A wait
    that names the unit itself (a pause, a pending gate, a held attempt, *checking*: a held
    review's pending fix check) joins *blockers*."""
    record = state.steps[owner.id]
    if step.kind == "cli" or not key:
        executor = "engine"
    elif step.agent or step.role == "reviewer" or "reviewer" in step.evidence:
        executor = "dispatch"
    else:
        executor = "driver"
    action, wake = executor, None
    if blockers:
        wake = WAKE_RESTORE if issued else WAKE_REPAIR
    elif state.paused:
        blockers.append("paused")
        wake = WAKE_CONTINUE
    elif finished(state, shape):
        action = "complete"
    elif liveness.gate_pending(owner, record):
        blockers.append(owner.id)
        wake = WAKE_OPERATOR
    elif held:
        blockers.append(checking or key)
        wake = WAKE_CHECK if checking else WAKE_INSPECT if step.kind == "cli" else WAKE_RETURN
    if blockers:
        action = "wait"
    return action, executor, wake


def decide(
    source: TicketSource, state: RunState, shape: WorkflowManifest, *, remote: bool = False
) -> Decision:
    from fr.isolation.marker import marker_at

    owner = steps.step_by_id(shape, state.cursor)
    record = state.steps[owner.id]
    step, key, item = next_unit(source, state, owner)
    requirements, supplied = _requirements(state, shape, owner, step)
    taken = tuple(n for n in requirements if n not in supplied)
    inputs = collect(source, state, taken)
    fields = execution(shape)
    changes = contract_changes(state, fields)
    contract = digest(fields)
    running = (units.unit_state(record, key) if item else record.state) == "running"
    held = liveness.hold_on(record, key, running=running)
    attempt = held.holder if held else None
    ticket = attempt.ticket if attempt else None
    from fr.run.fix_check import blocker

    code, waits = (blocker(state, key, ticket, inputs.tree) if ticket else None) or (None, False)
    blockers, drift, ineligible = _blockers(
        source, state, owner, key, inputs, attempt, changes, contract, None if waits else code
    )
    delivered = False
    if remote and finished(state, shape) and inputs.misplaced and blockers == [*inputs.problems]:
        # Another checkout than the run's: its inputs too were looked for in the wrong feature.
        theirs = inputs.delivered(source, state)
        read = collect(theirs, state, taken, delivered=True) if theirs else inputs
        if delivered := not read.problems:
            inputs, blockers, drift = read, [], Drift((), False, False, ())
    checking = code if waits else None
    action, executor, wake = _next_action(
        state, shape, owner, step, key, bool(held), ticket is not None, blockers, checking
    )
    phase = steps.item_phase(item) if item else None
    tier = effective_tier(step, owner)
    if phase and not ticket:
        tier = dispatch_tier(source.root, state, tier, phase, layout=source.layout)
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
            station=ticket.station,
            space=ticket.space,
            repo=ticket.repo,
            feature=ticket.feature,
            **ticket.terms,
        )
    if remote:
        terms.update(inputs.publication(source, state, ticket))
        if blockers or supplied:
            terms["remote_ready"] = False
        if supplied:
            terms["publication"] = "external inputs: " + ", ".join(supplied)
        if delivered:  # nothing is left to dispatch
            terms.update(remote_ready=False, publication="published")
    return Decision(
        owner, step, key, item, inputs, fields, changes, terms, drift, source.root, ineligible,
        delivered and source.layout.own != inputs.layout.own
        and (marker_at(source.root) or {}).get("branch") != state.branch,
    )  # fmt: skip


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
    decision = decide(checkout(root), state, shape)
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


def check_supersession(root: Path, state: RunState, shape: WorkflowManifest) -> None:
    """Never infer completion by abandoning an uncertain command or copying stale proof."""
    contract = digest(execution(shape))
    source = checkout(root)
    expected: dict[str, str] = {}
    for step in state.steps.values():
        for key in units.unit_keys(step):
            for attempt in units.attempts(step, key):
                ticket = attempt.ticket
                if not ticket or attempt.outcome in ("failed", "abandoned"):
                    continue
                if not attempt.returned:
                    verify_cursor(source, state, key, attempt)
                    if ticket.effect == "command":
                        raise AdoptError("uncertain command effect; inspect before superseding")
                if ticket.contract != contract:
                    raise AdoptError("execution changed; cannot transfer issued proof")
                expected.update(ticket.expected_inputs)
                expected.update(ticket.results or {})
                if ticket.station == "reviewer" or ticket.effect == "gate":
                    inputs = collect(source, state, ())
                    if inputs.product_changed(ticket):
                        raise AdoptError("product changed since review; cannot transfer proof")
    if expected:
        inputs = collect(source, state, tuple(expected))
        if inputs.problems:
            raise AdoptError(
                f"inputs cannot be read ({', '.join(inputs.problems)}); "
                "cannot transfer issued proof"
            )
        if changed := inputs.moved(expected):
            raise AdoptError(f"inputs changed ({', '.join(changed)}); cannot transfer issued proof")


def refresh_gate(source: TicketSource, state: RunState, shape: WorkflowManifest) -> RunState:
    """A CLI clearance covers exactly the approved command, inputs and code."""
    owner = steps.step_by_id(shape, state.cursor)
    record = state.steps.get(owner.id)
    if not record or owner.kind != "cli" or record.gate != "cleared" or record.state == "done":
        return state
    key = liveness.flat_unit_key(owner.id)
    prior = next(
        (
            a.ticket
            for a in reversed(units.attempts(record, key))
            if a.ticket and a.ticket.effect == "gate" and a.outcome == "done"
        ),
        None,
    )
    if not prior:
        return state
    inputs = collect(source, state, owner.needs)
    if owner.gate and prior.contract == digest(execution(shape)) and not inputs.drift(prior):
        return state
    if not owner.gate:
        raise RunStateError("approved gate removed; restore the workflow before proceeding")
    return steps.with_step(
        state, owner.id, record.model_copy(update={"gate": None, "answered_by": None})
    )


def start_command(root: Path, state: RunState, shape: WorkflowManifest, now: str) -> RunState:
    decision = decide(checkout(root), state, shape)
    record = state.steps[state.cursor]
    if units.open_attempt(record, decision.key):
        raise RunStateError("uncertain command effect; inspect before recovery")
    started = record.model_copy(update={"state": "running", "at": now})
    updated = units.with_attempt_appended(started, decision.key, Attempt(dispatched=now))
    return decision.issue(steps.with_step(state, state.cursor, updated), state)


@dataclass(frozen=True)
class Projected:
    """The exported unit, with the cursor and the shape it was decided from and why an input it
    takes is *unmet* (`Decision.unmet`), for a caller that names those apart."""

    state: RunState
    shape: WorkflowManifest
    unit: dict[str, Any]
    unmet: str | None = None


def project(source: TicketSource, run: str) -> dict[str, Any]:
    return projected(source, run).unit


def pending(root: Path, state: RunState) -> str | None:
    """`publication.waiting` for the checkout at *root*, unless the unit projected there is
    complete: a delivered run read from another feature's checkout waits for nothing."""
    from fr.run.publication import waiting

    why = waiting(root, state)
    if why is None:
        return None
    try:
        return None if project(checkout(root), state.run)["action"] == "complete" else why
    except RunStateError:
        return why


def projected(source: TicketSource, run: str) -> Projected:
    root, layout = source.root, source.layout
    try:
        state = source.load(run)
        shape = source.manifest(state)
        state = refresh_gate(source, state, shape)
        try:
            decision = decide(source, state, shape, remote=True)
        except (AdoptError, RunStateError) as error:
            if not steps.step_by_id(shape, state.cursor).iterates:
                raise
            what = "unreadable plan or phase selection"
            unit = {
                "version": 1,
                "run": state.run,
                "step": state.cursor,
                "action": "wait",
                "blockers": [f"{what}: {cause(error, root)}"],
                "wake": WAKE_REPAIR_PLAN,
                "remote_ready": False,
            }
            return Projected(state, shape, unit, f"{what}: {cause(error, root, layout.root)}")
        from fr.run.publication import waiting

        terms, unmet = decision.terms, decision.unmet
        if not source.published and (
            pending := waiting(root, state, layout, foreign=decision.foreign)
        ):
            unmet = None  # an interrupted write of this host explains what it left
            terms.update(
                action="wait",
                blockers=[pending],
                wake=WAKE_PUBLICATION,
                remote_ready=False,
                publication=pending,
                handoff=None,
            )
        return Projected(state, shape, {k: public(v) for k, v in terms.items()}, unmet)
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
            f"{run}: unreadable cursor, placement, workflow or plan input "
            f"({cause(error, root)}); repair before dispatch"
        ) from error
