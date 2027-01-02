"""The hand-back budget and the conflict and red decisions, moved out of `batch_drive`
(spec 2026-11-24-wave-queue-gaps §E) and re-exported there by name; and the batch conflict
lookups and the archive-conflict decisions (merge-truth R12), moved the same way (spec
2026-11-27-triage-leaves-split R3).

Pure: no git, no forge, no clock.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from fr.triage.model import (
    ArchiveConflictEvent,
    Batch,
    CloseoutEvent,
    ConflictEvent,
    DispatchEvent,
    HandbackOwedEvent,
    RedHandbackEvent,
)
from fr.triage.queue_handback import reissue_due
from fr.triage.replace_runner import continues_move

# ------------------------------------------------- conflict hand-back (§G)

HANDBACKS_PER_DISPATCH = 2
"""R22: hand-backs a batch gets per dispatch; the next conflict is held."""


def handbacks_since(
    events: Sequence[object], counted: Callable[[object], bool], *, reset: bool = True
) -> int:
    """The hand-back budget's one count: the events *counted* accepts, newest first, back
    to the batch's latest `dispatch` (*reset*), or all of them. Conflict (R22) and red
    (R10) hand-backs count per dispatch here."""
    n = 0
    for i in range(len(events) - 1, -1, -1):
        if reset and isinstance(events[i], DispatchEvent) and not continues_move(events, i):
            break  # a move's own dispatch continues the dispatch (R11): no reset
        n += counted(events[i])
    return n


def spends_handback(event: object) -> bool:
    """A conflict hand-back that spends the budget (R22): delivered, and not a re-issue
    (spec 2026-11-24-wave-queue-gaps R3)."""
    return isinstance(event, ConflictEvent) and event.delivered != "held" and not event.reissue


ConflictKind = Literal["skip", "reissue", "wait-behind", "held", "handback"]


@dataclass(frozen=True)
class ConflictDecision:
    """What drive does with a real merge conflict (spec 2026-10-06-verification-
    strategies §G): `behind` names the batch a `wait-behind` waits on."""

    kind: ConflictKind
    behind: str | None = None


def conflict_decision(
    events: Sequence[object],
    head: str,
    paths: Sequence[str],
    earlier_in_pass: Sequence[tuple[str, Sequence[str]]],
    leads: bool | None = None,
) -> ConflictDecision:
    """The pure decision on a conflict at *head* refusing *paths* (R21, R22).

    `skip`: a `conflict` event already exists for this head, so a restarted driver
    does not hand the same head back again (only a `reissue`, below, briefs it once more,
    free). `wait-behind`: a refused path is shared
    with a conflict met earlier in this pass (*earlier_in_pass*, `(batch, paths)` in
    train order), which is fixed first. `held`: two `session|fresh` hand-backs were
    made since the batch's latest `dispatch` event (held ones never count). Else
    `handback`.

    `reissue` (spec 2026-11-24-wave-queue-gaps R2, R3): the head's latest `conflict` event
    named a commit (`onto`) that no longer leads to `main` (*leads* False): the brief goes
    out again, free. Any other head with a `conflict` event is a `skip`.
    """
    if any(isinstance(e, ConflictEvent) and e.head == head for e in events):
        return ConflictDecision("reissue" if reissue_due(events, head, leads) else "skip")
    mine = set(paths)
    for batch_id, theirs in earlier_in_pass:
        if mine.intersection(theirs):
            return ConflictDecision("wait-behind", behind=batch_id)
    handed = handbacks_since(events, spends_handback)
    if handed >= HANDBACKS_PER_DISPATCH:
        return ConflictDecision("held")
    return ConflictDecision("handback")


# ------------------------------------------------- red recovery (merge-train-safety §C)

RED_HANDBACKS_PER_DISPATCH = 2
"""R10: red hand-backs a batch gets per dispatch, counted apart from conflict ones."""

RedDecisionKind = Literal["handback", "wait", "needs_you", "skip"]

TAKES_MESSAGE: frozenset[str] = frozenset({"idle", "done"})
"""R3: the session statuses that can take a message. A runner reports `done` for a turn that
finished and a session that can still be messaged (herdr, claude-cloud); `absent` is no
session."""


def takes_message(status: str | None) -> bool:
    """Whether a session in *status* can be messaged a hand-back."""
    return status in TAKES_MESSAGE


def red_decision(
    events: Sequence[object],
    pr: int,
    head: str,
    failing: Sequence[str],
    status: str,
) -> RedDecisionKind:
    """What the driver does with PR *pr* red at *head* (*failing* names the checks), by the
    first rule that applies (R10, R11):

    1. a `red_handback` event exists for (pr, head): `skip`;
    2. `RED_HANDBACKS_PER_DISPATCH` delivered hand-backs have gone out since the latest
       dispatch: `needs_you`;
    3. the session's *status*: one that takes a message (`idle`, `done`) is a `handback`,
       `absent` a `needs_you`, anything else `wait`.

    The rule that updated a red head fr itself made (R9's `reupdate`) is gone: the wave
    merge queue never updates a PR branch (spec 2026-11-19-wave-merge-queue R13, R22).
    """
    red = [e for e in events if isinstance(e, RedHandbackEvent)]
    if any(e.pr == pr and e.head == head for e in red):
        return "skip"
    handed = handbacks_since(
        events, lambda e: isinstance(e, RedHandbackEvent) and e.delivered == "session"
    )
    if handed >= RED_HANDBACKS_PER_DISPATCH:
        return "needs_you"
    if takes_message(status):
        return "handback"
    return "needs_you" if status == "absent" else "wait"


def owed_handback(batch: Batch, live_head: str) -> HandbackOwedEvent | None:
    """The queue's latest eject hand-back still owed at the PR's *live_head* (batch-driver-
    truth R9), else None. It is discharged only by a LATER event of this batch at the SAME
    head whose kind matches the reason (a `red_handback` for red, a `conflict` for conflict,
    whatever it delivered) or by the live head moving; one kind never discharges the other.
    Only the latest owed event at that head counts: an older one it superseded is stale."""
    for i in range(len(batch.events) - 1, -1, -1):
        owed = batch.events[i]
        if not (isinstance(owed, HandbackOwedEvent) and owed.head == live_head):
            continue
        match = RedHandbackEvent if owed.reason == "red" else ConflictEvent
        if any(isinstance(e, match) and e.head == owed.head for e in batch.events[i + 1 :]):
            return None  # the latest owed is discharged: an older one is stale (R10)
        return owed
    return None


def held_conflict(batch: Batch) -> ConflictEvent | None:
    """The batch's latest `conflict` event when it is `held` and no `dispatch` came after
    it (R22): the operator owns that conflict. A new dispatch resets the count; a move's own
    dispatch (`continues_move`, R11) is no new one."""
    for i in range(len(batch.events) - 1, -1, -1):
        event = batch.events[i]
        if isinstance(event, DispatchEvent) and not continues_move(batch.events, i):
            return None
        if isinstance(event, ConflictEvent):
            return event if event.delivered == "held" else None
    return None


def session_has_head(batch: Batch, head: str) -> bool:
    """Whether the last hand-back since the batch's latest `dispatch`, red or conflict, gave PR
    head *head* to a session (spec 2027-01-batch-wave-operations R10). A move's own dispatch
    (`continues_move`, R11) is no new one: the hand-back carries over it."""
    for i in range(len(batch.events) - 1, -1, -1):
        event = batch.events[i]
        if isinstance(event, DispatchEvent) and not continues_move(batch.events, i):
            return False
        if isinstance(event, RedHandbackEvent | ConflictEvent):
            return event.head == head and event.delivered in ("session", "fresh")
    return False


def conflict_at(batch: Batch, head: str) -> ConflictEvent | None:
    """The batch's latest `conflict` event at PR head *head*, whatever it delivered
    (batch-train-truth R18): a PR so recorded is never one to approve."""
    for event in reversed(batch.events):
        if isinstance(event, ConflictEvent) and event.head == head:
            return event
    return None


OWN_HEAD_GRACE: timedelta = timedelta(minutes=30)
"""How long a batch session has to fix its PR's own red or conflicting head before the PR is
a Need (gates-and-queue R32, review p5-r4): one bound for both, the same as an owed
eject hand-back's (`views.HANDBACK_OWED_AFTER`)."""


def own_head_overdue(
    events: Sequence[object], head: str, now: datetime
) -> RedHandbackEvent | ConflictEvent | None:
    """The first hand-back of the PR's own head *head* to a session (a red one, or a conflict
    delivered to a session or a fresh one) when it is older than `OWN_HEAD_GRACE`, else None.
    The first one starts the clock, so a second hand-back at the same head never restarts it;
    a new head does. A `held` conflict is `held_conflict`'s Need, not this one's. Pure."""
    first: RedHandbackEvent | ConflictEvent | None = None
    for event in events:
        if isinstance(event, DispatchEvent):
            first = None  # a new dispatch is a new session with its own time
        elif isinstance(event, RedHandbackEvent) and event.head == head:
            first = first or (event if event.delivered == "session" else None)
        elif isinstance(event, ConflictEvent) and event.head == head:
            first = first or (event if event.delivered in ("session", "fresh") else None)
    return first if first is not None and now - first.at > OWN_HEAD_GRACE else None


def fresh_conflicts(batch: Batch, *, since_dispatch: bool) -> int:
    """How many fresh conflict sessions the batch started: all of them (the next one's
    number), or only since its latest dispatch (whether one is the message target)."""
    return handbacks_since(
        batch.events,
        lambda e: isinstance(e, ConflictEvent) and e.delivered == "fresh",
        reset=since_dispatch,
    )


def conflict_item_id(repo: str, batch_id: str, n: int) -> str:
    """`<OWNER>/<REPO>/run/conflict-<batch-id>-<n>`: the *n*th fresh conflict session."""
    return f"{repo}/run/conflict-{batch_id}-{n}"


# ------------------------------------------ archive conflicts (merge-truth R12, §E)

ARCHIVE_HANDBACKS_PER_CLOSEOUT = 2
"""R12: hand-backs a conflicting archive PR gets per close-out before it is the operator's."""

ArchiveConflictKind = Literal["skip", "held", "handback"]


def archive_conflict_decision(events: Sequence[object], head: str) -> ArchiveConflictKind:
    """The pure decision on an archive PR conflicting at *head* (R12).

    `skip`: an `archive_conflict` event exists for this head, so a restarted driver
    does not hand the same head back again (an archive PR has no free re-issue; that is
    the batch PR's `conflict_decision`). `held`: two `session|fresh` hand-backs were
    made since the batch's latest close-out event (held ones never count; a batch PR's
    `conflict` events are another counter). Else `handback`."""
    if any(isinstance(e, ArchiveConflictEvent) and e.head == head for e in events):
        return "skip"
    handed = 0
    for event in reversed(events):
        if isinstance(event, CloseoutEvent):
            break
        if isinstance(event, ArchiveConflictEvent) and event.delivered != "held":
            handed += 1
    return "held" if handed >= ARCHIVE_HANDBACKS_PER_CLOSEOUT else "handback"


def held_archive_conflict(batch: Batch) -> ArchiveConflictEvent | None:
    """The batch's latest `archive_conflict` event when it is `held` and no close-out
    event came after it (R12): the operator owns that conflict."""
    for event in reversed(batch.events):
        if isinstance(event, CloseoutEvent):
            return None
        if isinstance(event, ArchiveConflictEvent):
            return event if event.delivered == "held" else None
    return None


def _held_archive_conflict(batch: Batch, head: str) -> bool:
    held = held_archive_conflict(batch)
    return held is not None and held.head == head


def archive_conflict_item_id(repo: str, batch_id: str, n: int) -> str:
    """`<OWNER>/<REPO>/run/archive-conflict-<batch-id>-<n>`: the *n*th fresh session
    started for the batch's conflicting archive PR."""
    return f"{repo}/run/archive-conflict-{batch_id}-{n}"


def fresh_sessions(repo: str, batch: Batch) -> tuple[tuple[str, str | None], ...]:
    """`(item id, runner)` of every fresh conflict and archive-conflict session *batch*'s
    events record, oldest first, numbered over the whole batch as the driver numbered them.
    The runner is the one of the dispatch, or the close-out, before the event; None when
    that names none (no such event, or a close-out made by hand)."""
    out: list[tuple[str, str | None]] = []
    dispatched: str | None = None
    closed: str | None = None
    conflicts = archives = 0
    for event in batch.events:
        if isinstance(event, DispatchEvent):
            dispatched = event.runner
        elif isinstance(event, CloseoutEvent):
            closed = None if event.runner == "hand" else event.runner
        elif isinstance(event, ConflictEvent) and event.delivered == "fresh":
            conflicts += 1
            out.append((conflict_item_id(repo, batch.id, conflicts), dispatched))
        elif isinstance(event, ArchiveConflictEvent) and event.delivered == "fresh":
            archives += 1
            out.append((archive_conflict_item_id(repo, batch.id, archives), closed))
    return tuple(out)
