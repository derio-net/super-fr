"""When a failing batch PR is handed back (spec 2026-11-30-batch-driver-truth R5, R10).

A red hand-back goes out only once the PR's run has delivered at its live head (or has no
run cursor at all, which today's driver already treats as the driver's to act on). While the
run's own loop is still at a step, or the cursor cannot be read, the hand-back waits and the
reason is said once per head and state.

Pure: no git, no forge, no clock.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import TYPE_CHECKING

from fr.triage.batch_drive_types import Action, LivePr

if TYPE_CHECKING:
    from fr.triage.readiness import Delivered


def red_action(bid: str, pr: LivePr) -> Action:
    # Said on every pass: the command's recovery (§C) decides whether this pass has
    # anything new to report, from the recorded events, not from memory.
    return Action("warn", bid, f"PR #{pr.number} CI failing at {pr.head[:12]}: "
                  f"{', '.join(pr.failing)}", pr=pr.number, head=pr.head, red=True,
                  checks=pr.failing)  # fmt: skip


def red_actions(
    bid: str, pr: LivePr, delivered: Delivered, warned: Collection[str]
) -> list[Action]:
    """The actions for batch *bid*'s failing PR: the red hand-back when its run delivered
    (or names no cursor), else one non-red warn per head and state, said once (*warned*)."""
    if delivered.state in ("delivered", "no-cursor"):
        return [red_action(bid, pr)]
    key = f"red-wait\0{bid}\0{pr.head}\0{delivered.state}"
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
