"""A collected close-out that was ended with no PR, whose session kept working and opened
one later (spec 2026-12-01-restart-fresh-sessions R7-R9, super-fr#1843).

Pure, and a leaf: the snapshot holds the driver's own read of the late PR
(`Snapshot.collected_revived`), and this module decides. A revived marker that is the only
close-out of its planned batches is adopted (`closeout-adopt`: the executor reopens it, and
its repo starts no new close-out this pass); one whose batches another open or merged
close-out also covers is a Need naming both (`closeout-duplicate`), raised once per PR. The
driver never merges, closes or reopens either PR itself.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fr.triage.batch_drive_types import Action

if TYPE_CHECKING:
    from fr.triage.batch_drive import Snapshot
    from fr.triage.model import CollectedCloseout


def revived_actions(snap: Snapshot) -> tuple[list[Action], frozenset[str]]:
    """The adopt and duplicate actions for every revived marker, in marker order, and the
    repos that adopt one this pass (their close-out start is skipped)."""
    actions: list[Action] = []
    adopting: set[str] = set()
    # open or merged close-outs; one adopted this pass counts from then on
    covering: list[CollectedCloseout] = [m for m in snap.closeouts if not m.closed]
    for marker in snap.closeouts:
        late = snap.collected_revived.get(marker.item)
        if late is None or not marker.closed or marker.pr is not None:
            continue
        first = (marker.planned or [""])[0]
        planned = set(marker.planned)
        rival = next(
            (m for m in covering if m.item != marker.item and planned & set(m.planned)), None
        )
        if rival is None:
            covering.append(marker)
            adopting.add(marker.repo)
            extra = snap.collected_revived_extra.get(marker.item, ())
            also = (
                f"; also open on {marker.branch}: {', '.join(f'#{n}' for n in extra)}; "
                "close the extras"
                if extra
                else ""
            )
            actions.append(Action(
                "closeout-adopt", first,
                f"close-out {marker.item} was ended with no PR, but PR #{late.number} opened "
                f"on {marker.branch} later: reopened; record it with `fr triage batch "
                f"closeout --branch {marker.branch} --yes`{also}",
                pr=late.number, key=marker.item,
            ))  # fmt: skip
            continue
        key = f"duplicate\0{marker.item}\0{late.number}"
        if key in snap.warned:
            continue
        actions.append(Action(
            "closeout-duplicate", first,
            f"duplicate close-out: PR #{late.number} on {marker.branch} ({marker.item}, ended "
            f"with no PR) and {rival.item} on {rival.branch} close out the same batches: "
            "close one by hand",
            pr=late.number, key=marker.item, head=key,
        ))  # fmt: skip
    return actions, frozenset(adopting)
