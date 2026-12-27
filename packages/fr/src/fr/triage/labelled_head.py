"""The head an approver labelled (spec 2026-12-07-gates-and-queue R33, #1815).

A first `approved-fr` approval is recorded at the head the approver saw: the newest head
pushed BEFORE the label event, read from the forge's push record of the head branch
(`GhClient.head_changes`), never the live head, which the approver may not have seen.
A commit's own date is no push time, so the PR timeline does not serve.

`first_head` is the one reading, pure over its inputs and the patch-id reader the settle
functions already hold. It answers `Labelled(head, patch_id)`, the pair to record, or
`Refused(why)`: the order cannot be told (a fork, a forge with no push record, a label and
a push at the same time, a record that does not end at the live head, a patch-id git cannot
read), or the head moved after the label and the move is not a clean succession by
patch-id. A refused approval records nothing, keeps the label, and reads `unapproved`.
`Refused.moved` tells the two apart.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from fr.ghclient import HeadChange
from fr.triage.label_trust import Unread, label_added_at
from fr.triage.timestamps import parse_aware

MOVED_WHY = "head moved after the approval"
RELABEL = "an approver removes the approval label and adds it again at the current head"
"""What the approver does about a head that moved after the label: the label stays on the PR
and counts for the head it named, so it is removed and added again (cf. `label_trust.REMEDY`)."""


@dataclass(frozen=True)
class Labelled:
    """The head to record the first approval at, and its patch-id (None when unread)."""

    head: str
    patch_id: str | None


@dataclass(frozen=True)
class Refused:
    """The approval is not recorded, because of *why*. *moved*: the label was added to
    another diff than the live one, so it counts only once it is added again; without it, what
    was labelled cannot be told, *unread* being the failed read behind it, if one was."""

    why: str
    moved: bool = False
    unread: Unread | None = None


def first_head(
    label_events: Sequence[dict[str, Any]],
    changes: Sequence[HeadChange] | None,
    label: str,
    live: str,
    live_patch_id: str | None,
    patch_id_of: Any,
    pr: int,
) -> Labelled | Refused:
    """Where PR *pr*'s first approval is recorded, its live head being *live* (patch-id
    *live_patch_id*). *label_events* are the PR's label events (`label_events`), *changes*
    the pushes of its head branch (None when the forge cannot give them). *patch_id_of*
    is the settle functions' reader, whose `clean_since(pr, approved, head)` judges a
    succession (absent: a patch-id match stands alone, as everywhere else)."""
    if changes is None:
        return Refused(
            "the forge keeps no push record that tells which head was labelled "
            "(a PR from a fork, or a log that does not reach back to the PR)"
        )
    added = label_added_at(label_events, label)
    labelled_at = parse_aware(added)
    if labelled_at is None:
        return Refused(f"the time the label was added could not be read ({added!r})")
    stamped: list[tuple[Any, HeadChange]] = []
    for change in changes:
        at = parse_aware(change.at)
        if at is None:
            return Refused(f"a push time could not be read ({change.at!r})")
        if at == labelled_at:
            return Refused(f"a push and the label share the time {change.at}: their order "
                           "cannot be told")  # fmt: skip
        stamped.append((at, change))
    before = [c for at, c in stamped if at < labelled_at]
    after = [c for at, c in stamped if at > labelled_at]
    if not before:
        return Refused("no push before the label is recorded")
    seen = before[-1].after
    if (after[-1] if after else before[-1]).after != live:
        return Refused("the push record does not end at the live head "
                       f"{live[:12]}: it cannot be trusted this pass")  # fmt: skip
    if not after:
        return Labelled(live, live_patch_id)
    # the head moved after the label: only a move that kept the diff counts
    if patch_id_of is None:
        return Refused(f"{MOVED_WHY}, and no patch-id reader is available")
    if any(c.forced for c in after):
        # no ancestry to follow: a patch-id says the diff text is equal, not what else changed
        # (wave-merge-queue R12, l-security-r1). The approver labels again.
        return Refused(f"{MOVED_WHY}: it was force-pushed; {RELABEL}", moved=True)
    labelled_id = patch_id_of(pr, seen)
    if labelled_id is None or live_patch_id is None:
        unread = seen if labelled_id is None else live
        why = f"{MOVED_WHY}, and the patch-id of {unread[:12]} could not be read"
        return Refused(why, unread=Unread(why))
    if labelled_id != live_patch_id:
        return Refused(f"{MOVED_WHY}: the diff changed; {RELABEL}", moved=True)
    since = getattr(patch_id_of, "clean_since", None)
    clean = True if since is None else since(pr, seen, live)
    if clean is None:
        why = f"{MOVED_WHY}, and git could not tell how {live[:12]} follows {seen[:12]}"
        return Refused(why, unread=Unread(why))
    if not clean:
        return Refused(f"{MOVED_WHY}: it is not a clean succession; {RELABEL}", moved=True)
    return Labelled(seen, labelled_id)
