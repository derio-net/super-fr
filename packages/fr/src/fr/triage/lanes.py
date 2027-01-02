"""The board's Needs-you lanes (spec 2026-10-14-exit-gates R17, R18, §F).

`lane_of` is the ONE function `kanban.column_of` and `views.needs_you` both call, so
"Needs you now" and the four columns cannot disagree. It reads the run cursor at the
batch PR's head (`PullRequest.cursor`), the approval verdict (the caller's judged one when it
has it, so a label whose adder may not approve keeps the card here: triage-board-fixes R1),
a live merge stop and the merged PR's gate labels; never session status (that stays a
secondary hint on the card).
A card leaves a lane through the person's own act: answering, approving, recording a pass.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from fr.gatebackfill.trackers import pass_command
from fr.gates import POST_MERGE_OPS_GATE as OPS
from fr.gates import GateInstance, gate_of
from fr.labels import (
    PRE_PASS_LABELS,
    awaiting_ops_pre,
    held_gates,
    malformed_gate_labels,
    malformed_holds,
    pre_merge_held,
    without_unvouched_passes,
)
from fr.triage.approval import (
    ApprovalVerdict,
    Unlabelled,
    Waiting,
    approval_verdict,
    conflict_waits,
    is_approved,
    not_read,
    unread_why,
)
from fr.triage.batch import batch_pr, derive_batch_stage
from fr.triage.batch_drive import LANDED, closeout_event, fact_ledger_unknown, fact_ledgers
from fr.triage.merge_stops import MergeStop, live_stop
from fr.triage.model import PLANLESS_HELD, Batch, Facts, PullRequest

Lane = Literal["needs-developer", "needs-reviewer", "needs-tester", "needs-devops"]


def lane_of_gate(gate: str) -> Lane:
    """The lane whose person passes *gate*: the tester's own, and DevOps for either ops gate
    (spec 2027-01-batch-wave-operations R13)."""
    return "needs-tester" if gate == "tester" else "needs-devops"


@dataclass(frozen=True)
class LaneVerdict:
    lane: Lane
    reason: str  # what the person owes, in the words a Need and a card hint share


def lane_of(
    batch: Batch,
    facts: Facts,
    stop: MergeStop | None = None,
    approval: ApprovalVerdict | None = None,
    driver_reruns: bool = False,
) -> LaneVerdict | None:
    """The lane *batch* sits in, or None. *stop* is the batch's live merge stop (the
    caller judged it live against the PR head). *approval* is the batch PR's approval as
    the caller judged it (`Snapshot.approvals`); None judges it from the facts here, where no
    label counts in a repo with an `approvers:` list. With
    *driver_reruns* the driver re-runs its cancelled-only CI: no Reviewer lane then."""
    if not batch.events:
        return None
    stage = derive_batch_stage(batch, facts)
    pr = batch_pr(batch, facts)
    if stage == "pr-open" and pr is not None:
        cursor = pr.cursor
        if cursor is not None and cursor.kind == "gate":
            return LaneVerdict(
                "needs-developer", f"run {cursor.run} is blocked on the {cursor.step} gate"
            )
        if cursor is not None and cursor.kind == "manual":
            return LaneVerdict(
                "needs-developer",
                f"run {cursor.run} waits on the manual unit {cursor.unit} of {cursor.step}",
            )
        if stop is not None:
            return LaneVerdict("needs-reviewer", f"merge stopped: {stop.reason}")
        unverified = _unverified(pr)
        labelled, planned = ops_pre_holds(pr)
        if planned and not labelled and cursor is not None:
            if cursor.pre_ops_unread in PLANLESS_HELD:  # gh#2174: a new review first
                return LaneVerdict("needs-developer", str(cursor.pre_ops_unread))
        if labelled or planned:
            why = awaiting_ops_pre(pr.number) + malformed_note(pr)
            doubt = cursor.pre_ops_unread if cursor is not None else None
            if not labelled:
                why += (f"; its run's plan could not be read: {doubt}" if doubt
                        else "; its run's plan has a pre-merge op, label or not")  # fmt: skip
            elif doubt and not pre_merge_held(unverified, old_pre=False):  # l-errors-r7
                why += f"; an old gate label holds it because {doubt}"
            return LaneVerdict("needs-devops", why)
        if cursor is not None and cursor.kind == "deliver-done":
            if driver_reruns:
                return None  # the driver's to re-run, not the reviewer's (review p1-r6)
            verdict = approval
            if verdict is None:
                waits = conflict_waits(batch.events, pr.head_oid, pr.mergeable, pr.merge_state)
                verdict = approval_verdict(
                    batch.events, pr.number, pr.head_oid, pr.labels, waits=waits
                )
                if facts.config_for(pr.repo).approvers is not None:
                    verdict = not_read(verdict)
            if unread_why(verdict):
                return None  # the driver's to read again, not the reviewer's
            if not is_approved(verdict) and not isinstance(verdict, Waiting):
                why = (f"; label not counted: {verdict.why}"
                       if isinstance(verdict, Unlabelled) and verdict.why else "")  # fmt: skip
                reason = f"PR #{pr.number} is delivered: approve it{why}"
                return LaneVerdict("needs-reviewer", reason)
        return None
    if stage in LANDED and closeout_event(batch) is None:
        ledger = fact_ledgers([batch], facts, {batch.id: stage}).get(batch.id)
        if ledger is not None and pr is not None:  # the ledger is this very PR's counted labels
            counted = pr.model_copy(update={"labels": sorted(ledger.labels)})
            return gated_pr_lane(counted, in_batch=True)
    return None


def _unverified(pr: PullRequest) -> list[str]:
    """R29c (review p3-r4): the board cannot verify a pass (marker, write-access adder,
    current diff); only the driver's settlement admits it, so a pass label alone holds."""
    return [n for n in pr.labels or [] if n not in PRE_PASS_LABELS]


def ops_pre_holds(pr: PullRequest) -> tuple[bool, bool]:
    """Whether `gate:ops-pre` holds open *pr*'s merge by a label (*labelled*) and by its run's
    plan (*planned*), as the DevOps lane reads it: the one rule `lane_of` and Operations' gate
    holds share (spec 2027-01-batch-wave-operations R13)."""
    cursor = pr.cursor
    # fr-ops R14: the DevOps stage owns the merge; an old `gate:devops` holds it only by the
    # plan's verdict at this head (gates-and-queue R29b), fail closed when unread
    old = cursor is None or pr.cursor_read != "read" or cursor.pre_ops
    # review t8-a1 (R29a): a delivered run whose plan has a pre-merge op (or could not be
    # read) waits for ops-pre with no label, as the queue holds it (`readiness.plan_holds`)
    planned = (cursor is not None and pr.cursor_read == "read"
               and cursor.kind == "deliver-done" and cursor.pre_ops)  # fmt: skip
    return bool(pre_merge_held(_unverified(pr), old_pre=old)), planned


TESTER_HINT = (
    "record its Test Plan steps and rows: fr tester gate --run <run> when an fr run "
    "delivered it; or "
)
"""What the Tester lane tells the operator before the pass command: a walk of the rows alone
passes nothing a recorded step or op still holds (spec 2026-12-01-gate-blockers-shared R5)."""


def gated_pr_lane(pr: PullRequest, *, in_batch: bool = False) -> LaneVerdict | None:
    """The lane a MERGED PR's held post-merge gate puts it in: Tester first, else DevOps
    (with an environment-scoped instance held, the first instance in the pass order);
    None when no gate is held (none labelled, or each passed) or its labels were never
    read. The ONE held-gate rule: `lane_of`'s landed batches and the board's gate-labelled
    PRs outside batches (gate-backfill R13) both ask it.

    The reason carries `trackers.pass_command`, which names `--notes`; for devops it
    names `--no-run-evidence`, as the board has no checkout to find the run in. A BATCH PR
    (*in_batch*) has a run cursor naming its branch, which refuses that escape, so its
    devops command names neither flag and `fr gate pass` resolves the run itself. A gate whose
    pass label collect could not count (`PullRequest.gate_labels`) may have passed: the reason
    says that it was not read and names no command."""
    doubt = uncounted_gates(pr)
    also = f"; {_doubt_note(doubt)}" if doubt else ""
    held = [GateInstance.parse(g) for g in held_gates(pr.labels or [])]
    if all(i.env is None for i in held):
        gates = sorted(held, key=lambda i: i.gate != "tester")  # unscoped: tester first
    else:
        # Review p2-r4: with an environment in play the pass order is R3's (unscoped devops,
        # unscoped tester, then devops before tester per environment). The board reads no
        # spec, so environments are grouped by name: within one environment the lane never
        # leads with a tester instance its ops-post instance still blocks.
        gates = sorted(held, key=lambda i: (i.env is not None, i.env or "", i.gate != OPS))
    if not gates:
        bad = malformed_holds(pr.labels)
        if doubt and not bad:
            first: Lane = "needs-tester" if "tester" in map(gate_of, doubt) else "needs-devops"
            return LaneVerdict(first, f"merged; {_doubt_note(doubt)}{malformed_note(pr)}")
        if not bad:
            return None
        # super-fr#1833: only a mistyped hold is left; it is no instance, so the lane names
        # the label to fix rather than a pass command
        lane_of_bad: Lane = "needs-tester" if "tester" in bad.values() else "needs-devops"
        return LaneVerdict(lane_of_bad, f"merged, held{malformed_note(pr)}{also}")
    owed = "; ".join(
        f"gate:{g} ({TESTER_HINT if g.gate == 'tester' else ''}"
        f"`{pass_command(str(g), pr.number, resolve_run=in_batch)}`)"
        for g in gates
    )
    lane = lane_of_gate(gates[0].gate)
    return LaneVerdict(lane, f"merged, held by {owed}{malformed_note(pr)}{also}")


def uncounted_gates(pr: PullRequest) -> list[str]:
    """The gate instances on merged *pr* that hold only if their pass label, whose count was not
    read, does not count; none when the count was read."""
    if pr.labels is None or pr.gate_labels() is not None:
        return []
    return sorted(held_gates(without_unvouched_passes(pr.labels, ())) - held_gates(pr.labels))


def _doubt_note(doubt: Sequence[str]) -> str:
    names = ", ".join(f"gate:{g}-passed" for g in doubt)
    return (f"whether {names} counts was not read, so the gate may still hold; the next collect "
            "reads it again")  # fmt: skip


def malformed_note(pr: PullRequest) -> str:
    """What the lane adds for a gate label that names a gate but does not parse (super-fr
    #1833): a mistyped hold holds its gate until it is relabelled, and a mistyped pass passes
    nothing; empty when there is neither."""
    holds = malformed_holds(pr.labels)
    passes = [n for n in malformed_gate_labels(pr.labels) if n not in holds]
    out = ""
    if holds:
        out += (
            f"; malformed gate label {', '.join(holds)} holds its gate until it is relabelled "
            "`gate:<gate>` or `gate:<gate>@<env>`"
        )
    if passes:
        out += f"; malformed gate label {', '.join(passes)} passes nothing"
    return out


def unlisted_gated_prs(
    batches: Sequence[Batch], facts: Facts, stops: Mapping[str, MergeStop]
) -> list[PullRequest]:
    """The merged PRs a gate holds (`Facts.gated_counted`) that are NOT already a Needs-you
    lane card of their batch: a PR whose batch `lane_of` places is listed through that
    batch, and one whose batch's ledger could not be read waits on `ledger-unread`
    (gate-backfill R13). A closed-out batch's PR is `lane_of`-less, so it is listed here."""
    covered: set[tuple[str, int]] = set()
    for b in batches:
        pr = batch_pr(b, facts)
        if pr is None:
            continue
        stage = derive_batch_stage(b, facts)
        unread = b.id in fact_ledger_unknown([b], facts, {b.id: stage})
        if unread or lane_of(b, facts, stops.get(b.id)) is not None:
            covered.add((pr.repo, pr.number))
    # R8: a PR whose count was not read is listed too, and `gated_pr_lane` says so
    return [p for p in facts.gated_counted(unread=True) if (p.repo, p.number) not in covered]


def live_stops(
    batches: Sequence[Batch], facts: Facts, stops: Mapping[str, MergeStop]
) -> dict[str, MergeStop]:
    """The recorded stops that still hold: the batch's PR is open, at the stopped head."""
    out: dict[str, MergeStop] = {}
    for b in batches:
        pr = batch_pr(b, facts)
        if pr is not None and pr.state == "OPEN":
            if (stop := live_stop(stops.get(b.id), pr.head_oid)) is not None:
                out[b.id] = stop
    return out
