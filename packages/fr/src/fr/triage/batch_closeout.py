"""The close-out the wave driver plans for a landed batch (spec
2026-12-03-metadata-off-product-branch R8, R9).

Under quiet and stealth a close-out is one in-process write to the placement branch
(`fr.closeout.close_out`, run by the executor as a `closeout-fr` action): no session, no
branch, no pull request. The batch engine serves only such a repo (spec
2026-12-09-gates-and-queue R30), so the collected close-out it once ran for a repo on the
`repo` placement, one session and one housekeeping PR per wave started through `fr triage
batch closeout`, is gone (review p5-r5); its start markers stay readable in the judgements.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fr.triage.batch_drive import closeout_hold
from fr.triage.batch_drive_types import Action
from fr.triage.model import Batch

if TYPE_CHECKING:
    from fr.triage.batch_drive import Snapshot

__all__ = [
    "REFUSED_HOLD",
    "UNREAD_CLONE",
    "UNREAD_PLACEMENT",
    "hold_text",
    "quiet_closeout",
]


# ------------------------------------------ the close-out under quiet and stealth (R8, R9)


UNREAD_PLACEMENT = "unread: "
"""The placement the driver records for a repo whose settings it could not read (review
p8-r4), followed by why: no `repo`, so the engine refuses it as unread (R30)."""
REFUSED_HOLD = "refused: "
"""How a `closeout_hold` the executor recorded for a refused close-out starts (l-errors-r7):
nothing was written, so it is a Need that is tried again on each pass that reads the
repo, not one that waits for the feature's inputs to change."""


def hold_text(hold: Any) -> str:
    """One `fr.closeout.Hold` as a `closeout_hold` reason: its reason, then the commands that
    record what it names (l-errors-r14), so the Need carries the exact command."""
    commands = tuple(getattr(hold, "commands", ()) or ())
    if not commands:
        return str(hold.reason)
    return f"{hold.reason} (record it: {' or '.join(f'`{c}`' for c in commands)})"


UNREAD_CLONE = "unread clone: "
"""The placement of a repo whose clone itself could not be read (a fetch that failed, no
clone): no `repo` either, and every other read of that clone fails the same way, so the
driver's clone-unread handling (gh#991, gh#921) decides the pass, as before."""


def quiet_closeout(batch: Batch, snap: Snapshot, due: bool) -> tuple[list[Action], int]:
    """What `drive_pass` plans for a landed, ungated batch of a quiet or stealth repo, or of
    one whose placement could not be read (spec 2026-12-03-metadata-off-product-branch R8,
    R9), and whether it is held (0 or 1).

    The close-out is one in-process write to the placement branch (`fr.closeout.close_out`,
    run by the executor as a `closeout-fr` action): no session, no branch, no pull request,
    no wave or repo to wait for. Not before it is due (`closeout_due`). An
    unread placement is a Need naming the read failure at once, and nothing starts (p8-r4). A
    `closeout_hold` the executor recorded is a Need, and the close-out is planned again only
    once the feature's inputs on the placement ref changed after it (`Snapshot.
    closeout_retry`, p8-r5), or when the operator runs `fr closeout feature` by hand."""
    from fr.triage.batch import recorded_branch

    feature = recorded_branch(batch)
    repo = snap.repos.get(batch.id, "")
    if (place := snap.placements.get(repo, "repo")).startswith((UNREAD_PLACEMENT, UNREAD_CLONE)):
        why = place.removeprefix(UNREAD_CLONE).removeprefix(UNREAD_PLACEMENT)  # due or not
        detail = (f"close-out of {feature} waits: the placement of {repo} cannot be read "
                  f"({why}), so the in-process close-out does not start until it can")  # fmt: skip
        return [Action("closeout-held", batch.id, detail, key=feature)], 1
    if not due:
        return [], 0
    hold = closeout_hold(batch)
    detail = f"close {feature} out in process: one write to the placement branch"
    if hold is not None and hold.reason.startswith(REFUSED_HOLD):  # nothing written: again
        need = (f"close-out of {feature} {hold.reason}; nothing was written, so the driver "
                "tries it again later: fix what it names, or run `fr closeout feature "
                f"--feature {feature}` yourself")  # fmt: skip
        return [Action("closeout-held", batch.id, need, key=hold.item),
                Action("closeout-fr", batch.id, detail, key=feature)], 1  # fmt: skip
    if hold is not None and batch.id not in snap.closeout_retry:
        detail = (f"close-out of {feature} held: {hold.reason}; record what it names (an "
                  "outcome with `fr closeout outcome`): the driver tries again once the "
                  "feature's files or its `after-merge/` directory change on the "
                  "placement branch, or run "
                  f"`fr closeout feature --feature {feature}` to retry now")  # fmt: skip
        return [Action("closeout-held", batch.id, detail, key=hold.item)], 1
    return [Action("closeout-fr", batch.id, detail, key=feature)], 0
