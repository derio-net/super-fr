"""When a failing batch PR is handed back (spec 2026-11-30-batch-driver-truth R5, R10).

A red hand-back goes out only once the PR's run has delivered at its live head (or has no
run cursor at all, which today's driver already treats as the driver's to act on). While the
run's own loop is still at a step, or the cursor cannot be read, the hand-back waits and the
reason is said once per head and state. A run at a step whose session is gone (`absent`) has
no loop left to own it: that red PR is handed back as before (lens review l-errors-r1), which
records `red_handback delivered: none` and shows a `red-pr` Need.

Pure: no git, no forge, no clock.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import TYPE_CHECKING

from fr.triage.batch_drive_types import Action, LivePr
from fr.triage.handback_rules import owed_handback
from fr.triage.model import Batch, RedHandbackEvent

if TYPE_CHECKING:
    from fr.triage.batch_drive import Snapshot
    from fr.triage.readiness import Delivered

RED_WAIT = "red-wait\0"
"""The key prefix of a red head whose hand-back waits on the run (R5): carried in the warn's
`head` and said once per key."""


CI_WAIT = "ci-wait\0"
"""The key prefix of a head waiting on its CI re-run (R13): carried in the warn's `head`."""


def run_owns_red(head: str) -> bool:
    """Whether a warn's *head* is the R5 key of a red head whose run is still at a step: the
    run's own loop owns it, so it is no Need. A red head whose cursor could not be read stays
    a `failing-ci` Need, since nothing will hand it back until the cursor reads."""
    return head.startswith(RED_WAIT) and head.endswith("\0at-step")


def red_action(bid: str, pr: LivePr) -> Action:
    # Said on every pass: the command's recovery (§C) decides whether this pass has
    # anything new to report, from the recorded events, not from memory.
    return Action("warn", bid, f"PR #{pr.number} CI failing at {pr.head[:12]}: "
                  f"{', '.join(pr.failing)}", pr=pr.number, head=pr.head, red=True,
                  checks=pr.failing)  # fmt: skip


def red_session(batch: Batch, pr: LivePr, sessions: Mapping[str, str]) -> str | None:
    """The status of *batch*'s session as the pass knows it (*sessions*, the snapshot's,
    by batch id). Where the pass read none (the board's facts-only snapshot), a red
    hand-back recorded at this PR and head with no session to take it says `absent`: the
    driver found the session gone there. None: not known."""
    if (status := sessions.get(batch.id)) is not None:
        return status
    gone = any(
        isinstance(e, RedHandbackEvent) and (e.pr, e.head) == (pr.number, pr.head)
        and e.delivered == "none"
        for e in batch.events
    )  # fmt: skip
    return "absent" if gone else None


def rerun_actions(bid: str, pr: LivePr, warned: Collection[str]) -> list[Action] | None:
    """The re-run (`ci-rerun`) or the once-per-head wait line for *pr*'s failing CI, or None
    when it is red as today (R12, R13): shared by a batch PR and a collected close-out PR."""
    verdict = pr.rerun
    if verdict is None or verdict.kind == "red":
        return None
    if verdict.kind == "rerun":
        runs = ", ".join(str(r) for r in verdict.runs)
        return [Action("ci-rerun", bid, f"PR #{pr.number} CI failed only on cancelled jobs at "
                       f"{pr.head[:12]}: re-run the failed jobs of run {runs}", pr=pr.number,
                       head=pr.head, runs=verdict.runs)]  # fmt: skip
    key = f"{CI_WAIT}{bid}\0{pr.head}"
    if key in warned:
        return []
    return [Action("warn", bid, f"PR #{pr.number} CI re-run under way at {pr.head[:12]}: waiting "
                   "for it", pr=pr.number, head=key)]  # fmt: skip


def red_actions(
    bid: str,
    pr: LivePr,
    delivered: Delivered,
    warned: Collection[str],
    session: str | None = None,
) -> list[Action]:
    """The actions for batch *bid*'s failing PR: the red hand-back when its run delivered
    (or names no cursor), or is at a step with its *session* `absent` (l-errors-r1: no loop
    is left to own it), else one non-red warn per head and state, said once (*warned*). A
    head whose CI failed only on cancelled jobs (`pr.rerun`) is re-run once, or waited on while
    the re-run goes, before any of that (batch-driver-resilience R12, R13)."""
    if (planned := rerun_actions(bid, pr, warned)) is not None:
        return planned
    if delivered.state in ("delivered", "no-cursor") or (
        delivered.state == "at-step" and session == "absent"
    ):
        return [red_action(bid, pr)]
    key = f"{RED_WAIT}{bid}\0{pr.head}\0{delivered.state}"
    if key in warned:
        return []
    tail = (
        f"{delivered.reason}: its own loop owns it"
        if delivered.state == "at-step"
        else f"{delivered.reason}: the hand-back waits"
    )
    return [
        Action("warn", bid, f"PR #{pr.number} CI failing at {pr.head[:12]}: "
               f"{', '.join(pr.failing)}; {tail}", pr=pr.number, head=key)
    ]  # fmt: skip


def owed_actions(snap: Snapshot) -> list[Action]:
    """One `eject-handback` per open batch PR whose queue eject still owes its session the
    hand-back (R9, R10): planned every pass until a later event discharges it, and counted
    pending, so the drive never reads done over it."""
    out: list[Action] = []
    for batch in snap.batches:
        pr = snap.live.get(batch.id)
        if pr is None or pr.state != "OPEN":
            continue
        owed = owed_handback(batch, pr.head)
        if owed is not None:
            out.append(
                Action("eject-handback", batch.id,
                       f"PR #{owed.pr} {owed.reason} hand-back owed at {owed.head[:12]}",
                       pr=owed.pr, head=owed.head)
            )  # fmt: skip
    return out
