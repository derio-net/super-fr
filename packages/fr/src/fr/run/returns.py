"""Attempt-local compare and replace. No disk read can silently extend an issue."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from fr.run import liveness, steps, tickets, units
from fr.run.model import Attempt, RunState, RunStateError, Ticket, Transition, workflow_schema
from fr.run.ticket_inputs import Input, digest
from fr.run.ticket_source import checkout
from fr.workflow.model import WorkflowManifest

if TYPE_CHECKING:
    from fr.record.model import OwnedEdit


def current(
    root: Path, state: RunState, owner: str, key: str, token: str | None, *, abandon: bool = False
) -> Ticket | None:
    attempt = units.open_attempt(state.steps[owner], key)
    if not attempt or not attempt.ticket:
        if token or workflow_schema(state) == 2:
            raise RunStateError(f"{key}: no matching open ticket")
        return None  # a pre-ticket legacy dispatch
    if owner != state.cursor or (
        token != attempt.ticket.id
        and (token or workflow_schema(state) == 2 or attempt.ticket.number > 1)
    ):
        raise RunStateError(f"{key}: missing or stale --ticket; use the issued identity")
    ticket = tickets.verify_cursor(checkout(root), state, key, attempt)
    if abandon and ticket.effect == "command":
        raise RunStateError("uncertain command effect; do not abandon or rerun")
    if not abandon:
        shape = steps.resolve_manifest_for_state(root, state)
        if ticket.contract != digest(fields := tickets.execution(shape)):
            changes = tickets.contract_changes(state, fields)
            raise RunStateError(
                f"{key}: changed contract ({', '.join(changes)}); {tickets.WAKE_RESTORE}"
            )
    return ticket


def transition(
    root: Path,
    state: RunState,
    key: str,
    attempt: Attempt,
    *,
    token: str,
    predecessor: str,
    event: Literal["claim", "evidence", "human"],
    results: dict[str, str],
) -> RunState:
    """For a checked writer: bind the result to the revision read before that write.

    Human and evidence writers own their separate proofs; neither may bless
    changes to an input merely by rereading the checkout after the write.
    """
    ticket = current(root, state, state.cursor, key, token)
    if not ticket or ticket.revision != predecessor:
        raise RunStateError(f"{key}: stale {event} predecessor")
    shape = steps.resolve_manifest_for_state(root, state)
    decision = tickets.decide(checkout(root), state, shape)
    if decision.key != key:
        raise RunStateError(f"{key}: not the unit fr issues now ({decision.key}) at {event}")
    if drift := decision.inputs.drift(ticket):
        what = "inputs cannot be read" if drift.problems else "inputs changed"
        raise RunStateError(f"{key}: {what} before {event} ({drift.reason()})")
    original = units.open_attempt(state.steps[state.cursor], key)
    if original is None or ticket.effect == "command":
        raise RunStateError("not an open agent or gate")
    if event == "claim" and (
        not attempt.agent
        or original.model_copy(
            update={
                "agent": attempt.agent,
                "agent_type": attempt.agent_type,
                "model": attempt.model,
                "harness": attempt.harness,
            }
        )
        != attempt
        or (original.agent and original.agent != attempt.agent)
    ):
        raise RunStateError("claim cannot replace attempt identity")
    if event == "claim" and original == attempt and not results:
        return state
    if event != "claim" and (not results or attempt != original):
        raise RunStateError(f"{key}: {event} needs evidence for the same attempt")
    if event == "claim" and results or results.keys() & ticket.inputs.keys():
        raise RunStateError("a claim or proof is not an edit")
    change = Transition(event=event, predecessor=predecessor, results=results)
    updated = ticket.model_copy(update={"transitions": (*ticket.transitions, change)})
    if event == "evidence" and "pr" in results:
        if state.pr:
            raise RunStateError("cannot replace an existing PR")
        state = state.model_copy(update={"pr": results["pr"]})
    return tickets.sealed(state, key, attempt, updated)


def refuse_group_over_issued(state: RunState, group: str) -> None:
    """A whole-group resolve never closes, or strands, an issued member attempt (spec §C):
    the member returns or is abandoned first, so no seal is left over a changed cursor."""
    for owner, key, attempt in liveness.open_attempts(state):
        if owner == group and attempt.ticket:
            raise RunStateError(
                f"{key}: return or abandon its issued attempt before resolving group {group}"
            )


def require_revision(
    state: RunState, ticket: Ticket, token: str | None, revision: str | None
) -> None:
    if token == ticket.id and revision == ticket.revision:
        return
    if workflow_schema(state) == 1 and not token and not revision and ticket.number == 1:
        return  # the original single-dispatch, legacy claim interface
    raise RunStateError("missing or stale --ticket and --revision; use the issued unit")


def before_pr(root: Path, state: RunState, token: str | None, revision: str | None) -> None:
    """Refuse an invalid ticket before the irreversible forge operation."""
    for owner, key, attempt in liveness.open_attempts(state):
        if not attempt.ticket:
            continue
        if attempt.ticket.effect != "agent" or not token or not revision:
            raise RunStateError(
                f"{key}: PR recording needs the open agent's --ticket and --revision"
            )
        require_revision(state, attempt.ticket, token, revision)
        current(root, state, owner, key, token)
        decision = tickets.decide(
            checkout(root), state, steps.resolve_manifest_for_state(root, state)
        )
        if decision.key != key or decision.stale:
            raise RunStateError("cannot publish over changed delivery inputs")
        return
    if (
        token
        or revision
        or workflow_schema(state) == 2
        or any(
            a.ticket
            for rec in state.steps.values()
            for k in units.unit_keys(rec)
            for a in units.attempts(rec, k)
        )
    ):
        raise RunStateError("PR evidence requires an open agent ticket")


def with_pr(root: Path, state: RunState, url: str) -> RunState:
    """Bind the existing PR writer to its pre-forge cursor, never a fresh read."""
    for owner, key, attempt in liveness.open_attempts(state):
        if attempt.ticket:
            return transition(
                root,
                state,
                key,
                attempt,
                token=attempt.ticket.id,
                predecessor=attempt.ticket.revision,
                event="evidence",
                results={"pr": url},
            )
    return state.model_copy(update={"pr": url})


def _journal_names(scope: str) -> tuple[str, ...]:
    """The inputs that are the run's journal of `scope`. A debug review needs its journal as
    `debug` (the file `debug` emitted) and emits `journal:debug`: one file under two names."""
    return (f"journal:{scope}", "debug") if scope == "debug" else (f"journal:{scope}",)


def _by_record_only(schema: int, ticket: Ticket, scope: str, *, closing: bool) -> bool:
    """Whether the journal of `scope`, an input of `ticket`, takes no entry from a journal verb
    (*closing*: one that closes or files a finding) while the ticket is open."""
    if f"journal:{scope}" in ticket.terms["emits"]:
        return schema != 1 or ticket.number != 1
    return not closing


def closes_by_record(root: Path, state: RunState, key: str, scope: str, fid: str) -> bool:
    """Whether the finding `fid` of the run's journal of `scope` can be closed only by the step
    record that returns the unit `key`: the unit's ticket holds the journal, or the journal has
    the finding from that record alone and loses it when the record is refused."""
    from fr.run.writes import RUN_WRITES

    writes = RUN_WRITES.get()
    if writes is not None and writes.guard and (scope, fid) in writes.guard.journaled:
        return True
    attempt = units.last_attempt(state, key)
    ticket = attempt.ticket if attempt is not None else None
    if ticket is None or not any(n in ticket.inputs for n in _journal_names(scope)):
        return False
    schema = steps.resolve_manifest_for_state(root, state).schema_version
    return _by_record_only(schema, ticket, scope, closing=True)


def journal_update(
    root: Path,
    scope: str,
    path: Path,
    writes: Mapping[Path, str | None],
    *,
    closing: bool = False,
) -> RunState | None:
    """A journal verb's append to an input of the open attempt, as a same-attempt transition.

    Two owners may append: a first-generation flag return through the one-entry
    verbs of the journal its step emits, and, on any schema, the closing verbs
    (`fr journal resolve`, `fr journal file`; *closing*) on a journal the attempt
    reads without emitting it, so a deliver may file or resolve its leftovers
    (spec §C). Never adopt arbitrary journal contents: only the overlay built by
    the verb, appended to the issued preimage, under the same lock as its cursor
    commit; an input that already drifted refuses.
    """
    from fr.run.running import runs_on_branch

    emitted, names = f"journal:{scope}", _journal_names(scope)
    runs, unreadable = runs_on_branch(root)
    if unreadable:
        raise RunStateError("cannot determine which ticket owns the journal")
    updated = None
    for state in runs:
        for owner, key, attempt in liveness.open_attempts(state):
            ticket = attempt.ticket
            name = next((n for n in names if ticket and n in ticket.inputs), None)
            if not ticket or name is None:
                continue
            shape = steps.resolve_manifest_for_state(root, state)
            decision = tickets.decide(checkout(root), state, shape)
            entry = decision.inputs.files.get(name)
            if not entry or entry.path != path:
                continue
            emits = emitted in ticket.terms["emits"]
            after = writes.get(path)
            if (
                updated
                or _by_record_only(shape.schema_version, ticket, scope, closing=closing)
                or owner != state.cursor
                or decision.key != key
                or decision.stale
                or after is None
                or (not emits and not after.startswith(path.read_text() if path.is_file() else ""))
            ):
                raise RunStateError(f"{name}: use the issued step record; cannot amend this input")
            tickets.verify_cursor(checkout(root), state, key, attempt)
            change = Transition(
                event="journal", predecessor=ticket.revision, results={name: entry.read(writes)}
            )
            updated = tickets.sealed(
                state,
                key,
                attempt,
                ticket.model_copy(update={"transitions": (*ticket.transitions, change)}),
            )
    return updated


def finish_command(
    root: Path,
    state: RunState,
    shape: WorkflowManifest,
    code: int,
    output: str,
    status: Literal["done", "failed"],
) -> RunState:
    from fr.run.brief import close_dispatch

    key = liveness.flat_unit_key(state.cursor)
    attempt = units.open_attempt(state.steps[state.cursor], key)
    assert attempt and attempt.ticket and attempt.ticket.effect == "command"
    permit = authorize(
        root,
        state,
        shape,
        state.cursor,
        None,
        attempt.ticket.id,
        digest((code, output, status)),
        {},
    )
    assert permit
    if status == "failed":
        permit = replace(permit, refusal="failed", reason=f"command exited {code}")
    checked = permit.accept(root, state, shape)
    return steps.with_step(
        checked, state.cursor, close_dispatch(checked.steps[state.cursor], key, status)
    )


@dataclass(frozen=True)
class Permit:
    owner: str
    key: str
    ticket: Ticket
    request: str
    before: dict[str, str]
    files: dict[str, Input]

    def accept(
        self,
        root: Path,
        state: RunState,
        shape: WorkflowManifest,
    ) -> RunState:
        from fr.run import fix_check
        from fr.run.unobserved import note_fix_checks

        attempt = units.open_attempt(state.steps[self.owner], self.key)
        if (
            not attempt
            or tickets.verify_cursor(checkout(root), state, self.key, attempt) != self.ticket
        ):
            raise RunStateError("attempt changed during record application")
        if self.ticket.contract != digest(tickets.execution(shape)):
            raise RunStateError("contract changed during record application")
        issued = self.ticket
        if self.settled is not None and self.settled != self.ticket:
            # The round fr read for this return, sealed in this write (spec
            # 2026-12-batch-review-convergence §The fix check).
            sealed = tickets.sealed(state, self.key, attempt, self.settled)
            reopened = units.open_attempt(sealed.steps[self.owner], self.key)
            assert reopened is not None and reopened.ticket is not None
            issued = reopened.ticket
        note_fix_checks(fix_check.witness(issued))
        results = {}
        for name, entry in self.files.items():
            # A directory must still match in every other file, not just its phase file.
            after = entry.read()
            if after != self.overlay_results.get(name, self.before[name]):
                raise RunStateError(f"unowned {name} replacement during return")
            if after != self.ticket.inputs[name]:
                results[name] = after
        from fr.run.writes import RUN_WRITES

        accepted = issued.model_copy(
            update={
                "receipt": self.request,
                "results": results,
                "refusal": self.refusal,
                "reason": self.reason,
                "reported": self.reported,
            }
        )
        if shape.schema_version == 2 and (writes := RUN_WRITES.get()):
            writes.returning = (accepted, self.owner, self.key)
        return tickets.replace(state, self.key, attempt.model_copy(update={"ticket": accepted}))

    overlay_results: dict[str, str]
    settled: Ticket | None = None
    """The ticket with its pending fix check answered (`fr.run.fix_check.settle`), written
    with the return; `None` when nothing was settled."""
    corrected_spec: Path | None = None
    followup: str | None = None
    refusal: Literal["failed", "blocked"] | None = None
    reason: str | None = None
    reported: dict[str, str] | None = None

    def prepare(self, writes: Mapping[Path, str | None]) -> None:
        for name, entry in self.files.items():
            if entry.read() != self.before[name]:
                raise RunStateError(f"{name} changed before record application")
            self.overlay_results[name] = entry.read(writes)


def authorize(
    root: Path,
    state: RunState,
    shape: WorkflowManifest,
    step_id: str,
    item: str | None,
    token: str | None,
    request: str,
    edits: Mapping[str, OwnedEdit],
) -> Permit | None:
    step, group = steps.find_step(shape, step_id)
    owner = group or step
    if (
        shape.schema_version == 1
        and not token
        and not edits
        and not any(
            a.ticket
            for k in units.unit_keys(state.steps[owner.id])
            for a in units.attempts(state.steps[owner.id], k)
        )
    ):
        return None
    key = steps.unit_key(root, state, step, group, item)
    ticket = current(root, state, owner.id, key, token)
    if not ticket:
        if state.steps[owner.id].state != "done" and any(
            a.ticket for a in units.attempts(state.steps[owner.id], key)
        ):
            raise RunStateError(f"{key}: no matching open ticket; redispatch first")
        if edits:
            raise RunStateError("edits require an issued ticket")
        return None
    decision = tickets.decide(checkout(root), state, shape)
    if decision.key != key or decision.step.id != step_id or decision.item != item:
        raise RunStateError(f"{key}: not the issued unit")
    data = decision.inputs
    drift = data.drift(ticket)
    if drift.problems:
        raise RunStateError(", ".join(drift.problems))
    if drift.source:
        raise RunStateError(f"{key}: placement, feature or logical input identity changed")
    from fr.run import fix_check

    # A pending fix check is settled first; any change it does not cover keeps the refusal,
    # which names both ways on (spec 2026-12-batch-review-convergence R1, R2).
    settled = fix_check.settle(root, state, key, ticket, data.tree, os.environ)
    expected = ticket.expected_inputs
    if edits:
        expected = expected.copy()
    emits = step.emits or owner.emits
    corrected_spec = None
    for name, change in edits.items():
        if name.startswith("journal:") or name == "debug":
            raise RunStateError(f"{name}: use journal entries, not direct journal edits")
        in_place = name == "spec" and shape.schema_version == 2 and "spec:edit" in emits
        if (
            (name not in emits and not in_place)
            or name not in data.files
            or expected.get(name) != change.before
        ):
            raise RunStateError(
                f"{name}: edit is not owned by this ticket or has the wrong preimage"
            )
        expected[name] = change.after
        if in_place:
            corrected_spec = data.files[name].path
    if moved := data.drift(ticket, expected).inputs:
        raise RunStateError(
            f"{key}: input changed outside this attempt: {', '.join(moved)}; {tickets.WAKE_RESTORE}"
        )
    return Permit(
        owner.id,
        key,
        ticket,
        request,
        data.revisions,
        data.files,
        {},
        settled=settled if settled != ticket else None,
        corrected_spec=corrected_spec,
    )


def replay(state: RunState, token: str | None, request: str) -> bool:
    if not token:
        return False
    for record in state.steps.values():
        for key in units.unit_keys(record):
            for attempt in units.attempts(record, key):
                if attempt.ticket and attempt.ticket.id == token:
                    if not attempt.returned:
                        return False
                    if attempt.outcome == "abandoned" or attempt.ticket.receipt != request:
                        raise RunStateError(f"{key}: ticket already closed with a different result")
                    return True
    raise RunStateError("unknown or stale ticket")
