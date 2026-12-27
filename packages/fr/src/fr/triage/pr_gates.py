"""The post-merge gate pass of a merged PR, batch or not (spec 2026-11-28-tester-gate-auto-pass
R1-R3, R8; exit-gates R13, R14).

Pure: a `GateLedger` in, the `awaiting-live` and `gate-pass` actions out. `batch_drive`
calls `gate_actions` for each gated landed batch and for each `LooseLedger`, so both routes
share one rule. This module never imports `batch_drive`, which imports it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from fr.gates import POST_MERGE_OPS_GATE as OPS
from fr.gates import GateInstance, ordered_instances
from fr.labels import held_gates, malformed_holds, pass_spelling
from fr.triage.batch import batch_pr
from fr.triage.batch_drive_types import Action, GateLedger, LooseLedger
from fr.triage.model import Batch, CloseoutEvent, Facts
from fr.verification.labels import GATE_PASS_MARKER, walker_command


def gate_actions(
    owner: str,
    repo: str,
    ledger: GateLedger,
    awaiting_unlabelled: Iterable[str],
    labelled: set[str],
) -> list[Action]:
    """R13, R14 for one merged PR holding a post-merge gate: `fr:awaiting-live` on each open
    issue its held gates' rows cite that lacks it (once per issue, *labelled* being shared
    across the pass), then a `gate-pass` for each held gate whose rows ALL read walked AND whose
    `gate_blockers` (the check `fr gate pass --run` makes: recorded Test Plan steps, ops and
    rows, spec 2026-12-01-gate-blockers-shared R2) is known and empty; walked rows that something
    else still holds plan a `gate-held` report naming each blocker and the walker. A gate
    with no row (a run-level gate) passes only explicitly, through `fr gate pass`; rows never
    read plan nothing. *owner* is the batch id, or "" for a PR outside every batch, whose
    actions then carry *repo*. A PR whose landing baseline is unknown (spec
    2026-12-batch-landing-evidence R6) labels nothing and passes nothing: each held gate is
    a `gate-held` report naming the reason, the walker and the pass by hand."""
    where = repo if not owner else ""
    mistyped = malformed_holds(ledger.labels)
    if ledger.unknown is not None:
        return [
            Action("gate-held", owner, f"PR #{ledger.pr}: gate:{gate} not passed: its rows "
                   f"cannot be read as PR #{ledger.pr} landed them ({ledger.unknown}); "
                   f"{_by_hand(ledger, gate)}", pr=ledger.pr, gate=gate, repo=where,
                   run=ledger.run, key=ledger.unknown_cause)
            for gate in ordered_instances(held_gates(ledger.labels), ())
        ] + _mistyped(owner, where, ledger, mistyped)  # fmt: skip
    if ledger.rows is None:
        return []
    unlabelled = frozenset(awaiting_unlabelled)
    out: list[Action] = []
    held = held_gates(ledger.labels)
    rows = [r for r in ledger.rows if r.gate in held]
    for ref in sorted({i for r in rows for i in r.issues}):
        if ref in unlabelled and ref not in labelled:
            labelled.add(ref)
            out.append(Action("awaiting-live", owner, f"label {ref} fr:awaiting-live",
                              pr=ledger.pr, key=ref, repo=where))  # fmt: skip
    # R3's order (review p2-r3): an earlier instance is tried first, so a pass the order
    # check would refuse is not planned ahead of the one that unblocks it.
    for gate in ordered_instances(held, ledger.envs or ()) if not mistyped else ():
        # a mistyped hold refuses every pass's order check (super-fr#1833): plan none
        devops = GateInstance.parse(gate).gate == OPS
        if devops and ledger.promotion_unknown:
            # every ops-post instance may be the ops' (l-errors-r4), the run's own gate too
            # (l-security-r6): each is reported. The reason may name only the unscoped one, which
            # is all an exit with unreadable ops holds (l-errors-r11). A planless fix's ops were
            # never looked for: nothing is said of it (l-security-r9)
            if ledger.planless:
                continue
            unread = ledger.blockers_unknown
            why = unread.get(gate) or unread.get(OPS) or "the run's operations cannot be read"
            out.append(Action("gate-held", owner, f"PR #{ledger.pr}: gate:{gate} not passed: "
                              f"{why}; {_by_hand(ledger, gate)}", pr=ledger.pr, gate=gate,
                              repo=where, run=ledger.run))  # fmt: skip
            continue
        if gate == ledger.run_gate and not ledger.run_gate_inherited:
            continue  # p4-r3: no row stands for the run gate, so no walk passes it
        if gate in ledger.promoted or (devops and ledger.ops_promoted and not ledger.promoted):
            # fr-ops R13: the ops' evidence passes it, through `fr gate pass` (R2a)
            continue
        mine = [r for r in rows if r.gate == gate]
        left_out = [r.id for r in mine if r.left_out]
        if left_out and all(r.walked or r.left_out for r in mine):
            out.append(_left_out(owner, where, ledger, gate, left_out))
            continue
        if mine and all(r.walked for r in mine):
            held_by = _held_by(ledger, gate)
            if held_by is not None:
                walker = walker_command(gate, ledger.run)
                out.append(
                    Action("gate-held", owner, f"PR #{ledger.pr}: gate:{gate} not passed, rows "
                           f"walked but {held_by}; record them with `{walker}`", pr=ledger.pr,
                           gate=gate, repo=where, run=ledger.run)
                )  # fmt: skip
                continue
            ids = ", ".join(r.id for r in mine)
            why = f"every row the {gate} gate gates reads walked ({ids})"
            out.append(
                Action("gate-pass", owner, f"PR #{ledger.pr}: {why}", pr=ledger.pr, gate=gate,
                       repo=where, envs=ledger.envs, run=ledger.run)
            )  # fmt: skip
    return out + _mistyped(owner, where, ledger, mistyped)


def _left_out(owner: str, where: str, ledger: GateLedger, gate: str, rows: list[str]) -> Action:
    """The `gate-held` report of a gate whose rows read walked, some of them only with walks
    the PR's landing already held (`GatedRow.left_out`, spec 2026-12-batch-landing-evidence
    R7), which count for nothing: the blockers say what is owed now."""
    held_by = _held_by(ledger, gate)
    why = f" ({held_by})" if held_by else ""
    walker = walker_command(gate, ledger.run)
    return Action(
        "gate-held", owner, f"PR #{ledger.pr}: gate:{gate} not passed: rows {', '.join(rows)} "
        f"read walked, but a walk recorded before the PR merged counts for nothing{why}; "
        f"record what is owed with `{walker}`",
        pr=ledger.pr, gate=gate, repo=where, run=ledger.run,
    )  # fmt: skip


def _mistyped(owner: str, where: str, ledger: GateLedger, mistyped: dict[str, str]) -> list[Action]:
    """super-fr#1833: a mistyped hold is no instance, so nothing passes it; it is reported (once
    per cause) until it is relabelled, and the PR stays held meanwhile."""
    return [
        Action("gate-held", owner, f"PR #{ledger.pr}: {label} is not a gate instance and "
               f"holds the {base} gate until it is relabelled `gate:{base}` or "
               f"`gate:{base}@<env>`", pr=ledger.pr, gate=base, repo=where, run=ledger.run)
        for label, base in mistyped.items()
    ]  # fmt: skip


def _by_hand(ledger: GateLedger, gate: str) -> str:
    """How to settle *gate* while its PR's landing is unknown, or its run's ops cannot be read,
    as commands that run as printed once the placeholders are filled: its walker, then `fr gate
    pass` with the notes it needs and the run when the branch has more than one. Under stealth
    `fr gate pass` and the walkers' pass are refused in the workspace (R24), so the walker
    records the walk and a person changes the label (review l-errors-r9), with the marker comment
    a pass label needs to count (`ops_pre_pass.vouched_passes`). An unknown landing
    does not tell whether the run has a plan, so a walker that refuses a run without one is
    named for a run with a plan only (review l-security-r9)."""
    runs = ledger.unknown_runs
    run = ledger.run or (f"<{' or '.join(runs)}>" if len(runs) > 1 else None)
    walker = walker_command(gate, run)
    walk = f"walk it with `{walker}`"
    if ledger.unknown is not None and not ledger.by_hand:
        walk += " (a run with a plan only)"  # stealth: no walker serves a run without one
    elif ledger.unknown is not None and GateInstance.parse(gate).gate == OPS:
        walk += (f" (a run with a plan) or `fr ops apply <op> --run {run or '<id>'} --yes` in an "
                 "ops workspace for each of its ops (a fix with no plan)")  # fmt: skip
    if not ledger.by_hand:
        try:
            held, passed = pass_spelling(gate, ledger.labels)
            swap = f"changes `{held}` to `{passed}` there"
        except ValueError:
            swap = "passes it there by hand"
        return (
            f"{walk}; fr gate pass and the walker's pass are refused in a "
            f"stealth workspace, so a person with write access to the target {swap} and comments "
            f"`{GATE_PASS_MARKER}{gate} -->` on the PR: a pass label counts only with that comment"
        )
    choose = f" --run {run}" if len(runs) > 1 and run else ""
    return (
        f"{walk} and pass it with `fr gate pass --pr {ledger.pr} --gate {gate}"
        f'{choose} --notes "<what you walked>" --yes`'
    )


def _held_by(ledger: GateLedger, gate: str) -> str | None:
    """Why walked rows alone do not pass *gate* (spec 2026-12-01-gate-blockers-shared R2): the
    blockers `gate_blockers` gave, the reason they could not be computed, or that they were
    not read; None when they were computed and nothing holds the gate."""
    if gate in ledger.blockers:
        lines = ledger.blockers[gate]
        return "; ".join(lines) if lines else None
    if gate in ledger.blockers_unknown:
        return f"its blockers cannot be read ({ledger.blockers_unknown[gate]})"
    return f"run {ledger.run}'s exit holds no {gate} gate"


def _closed_out(batch: Batch) -> bool:
    return any(isinstance(e, CloseoutEvent) for e in batch.events)


def loose_prs(facts: Facts, batches: Sequence[Batch]) -> list[LooseLedger]:
    """R1, R8: each merged PR a gate holds (`Facts.gated_counted`) that is not the PR of a
    batch with no close-out event (that batch's own route covers it). A closed-out one is loose:
    the batch route skips it. A PR from a fork, or one whose origin was never read
    (`cross_repo` not False), is never loose: its head branch is the fork's, so a cursor of
    the same name proves nothing about it. The rows are not read here (None)."""
    covered = {
        (pr.repo, pr.number)
        for b in batches
        if not _closed_out(b) and (pr := batch_pr(b, facts)) is not None
    }
    return [
        LooseLedger(p.repo, p.number, p.head_ref, GateLedger(p.number, frozenset(p.labels or ())))
        for p in facts.gated_counted(unread=False)  # R8: counted, and only once read
        if (p.repo, p.number) not in covered and p.labels is not None and p.cross_repo is False
    ]
