"""The one permitted spec edit made by a running plan writer."""

from dataclasses import dataclass
from pathlib import Path

from fr import refs
from fr.run import liveness, returns, running, steps, tickets
from fr.run.model import (
    Attempt,
    RunState,
    RunStateError,
    Ticket,
    Transition,
    run_path,
    save_run_state,
)
from fr.run.ticket_inputs import revision
from fr.run.ticket_source import checkout
from fr.spec_table import SPEC_TABLE_HEADER_RE, ensure_section_text, with_plan_row


@dataclass(frozen=True)
class PlanTable:
    state: RunState
    key: str
    attempt: Attempt
    ticket: Ticket
    spec: Path
    original: str

    def record(self, root: Path, slug: str, repo: str) -> Path:
        text = self.original
        if not SPEC_TABLE_HEADER_RE.search(text):
            text = ensure_section_text(text)
        expected = with_plan_row(
            self.spec, text, plan_name=slug, repo=repo, file=slug, depends_on="—"
        )
        after = revision("spec", self.spec, {self.spec: expected})
        if revision("spec", self.spec) != after:
            raise RunStateError("spec changed outside the plan table; restore before returning")
        tickets.verify_cursor(checkout(root), self.state, self.key, self.attempt)
        transition = Transition(
            event="plan-table", predecessor=self.ticket.revision, results={"spec": after}
        )
        updated = self.ticket.model_copy(
            update={"transitions": (*self.ticket.transitions, transition)}
        )
        save_run_state(root, tickets.sealed(self.state, self.key, self.attempt, updated))
        return run_path(root, self.state.run)


def before_create(
    root: Path, spec: Path | None, token: str | None, predecessor: str | None
) -> PlanTable | None:
    if spec is None and not (token or predecessor):
        return None
    runs, unreadable = running.runs_on_branch(root)
    if unreadable:
        files = "; ".join(f"{path} ({why})" for path, why in unreadable)
        raise RunStateError(
            f"cannot determine which planning ticket owns the spec: unreadable run "
            f"cursor(s): {files}"
        )
    candidates = [
        (run, key, attempt)
        for run in runs
        for owner, key, attempt in liveness.open_attempts(run)
        if owner == "plan" and attempt.ticket and "spec" in attempt.ticket.inputs
    ]
    if not candidates and not (token or predecessor):
        return None
    if len(candidates) != 1:
        found = ", ".join(f"{run.run} {key}" for run, key, _ in candidates) or "none"
        raise RunStateError(
            f"spec table edit needs exactly one open planning ticket; found "
            f"{len(candidates)}: {found}"
        )
    state, key, attempt = candidates[0]
    if spec is None:
        raise RunStateError(f"plan create for planning ticket {key} names no spec: pass --spec")
    ticket = returns.current(root, state, state.cursor, key, token)
    assert ticket is not None
    returns.require_revision(state, ticket, token, predecessor)
    decision = tickets.decide(checkout(root), state, steps.resolve_manifest_for_state(root, state))
    entry = decision.inputs.files.get("spec")
    named = (root / spec).resolve()
    if not named.is_file():
        named = refs.resolve_spec_ref(str(spec), root).path or named
    if not entry:
        raise RunStateError(f"planning ticket {key} was issued no spec")
    if entry.path.resolve() != named.resolve():
        raise RunStateError(
            f"{spec} is not the spec planning ticket {key} was issued ({entry.name})"
        )
    if decision.stale:
        blockers = ", ".join(decision.terms["blockers"])
        raise RunStateError(
            f"planning ticket {key} is stale ({blockers}; "
            f"{decision.inputs.drift(ticket).reason() or 'no input moved'}): "
            f"{tickets.WAKE_RESTORE}"
        )
    original = entry.path.read_text()
    if entry.read({entry.path: original}) != entry.revision or not entry.same(
        ticket.expected_inputs["spec"]
    ):
        raise RunStateError("spec changed before plan create")
    return PlanTable(state, key, attempt, ticket, entry.path, original)
