"""The facts a queue decision reads, rebuilt from the queue's durable records (spec
2026-12-09-gates-and-queue R34, #1912).

A driver that runs one process per pass decides exactly as a long-lived one does only when no
decision reads a fact kept in memory. The executor writes each fact as an event of the queue
record before it acts on it (`queue_conflict`, `queue_trial`, `queue_wait`, `queue_merged`;
judgements schema 17), and these pure readers fold it back from the records: the next pass's
planner (`QueueSnapshot.conflicts`, `.trials`) and the executor itself (which trial has run,
when a landing began to wait, which landing read back merged). The slot leases are folded the
same way, by `fr.triage.wave_queue.slot_leases`.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from fr.triage.model import (
    QueueBuiltEvent,
    QueueConflictEvent,
    QueueEjectEvent,
    QueueHaltEvent,
    QueueLandEvent,
    QueueMergedEvent,
    QueueRecord,
    QueueSlotLostEvent,
    QueueTrainEndEvent,
    QueueTrialEvent,
    QueueWaitEvent,
)
from fr.triage.wave_queue import BuildConflict, entry_key


def _events(records: Sequence[QueueRecord]) -> list[object]:
    return [e for r in records for e in r.events]


def durable_conflicts(records: Sequence[QueueRecord]) -> dict[str, BuildConflict]:
    """Entry key -> the conflict its last build met (R6), from *records* (this scope's of one
    repo, oldest first): a `queue_conflict` stands until the entry is built or ejected."""
    out: dict[str, BuildConflict] = {}
    for event in _events(records):
        if isinstance(event, QueueConflictEvent):
            out[entry_key(event.entry)] = BuildConflict(
                event.head, tuple(event.paths), event.detail, event.onto
            )
        elif isinstance(event, QueueBuiltEvent | QueueEjectEvent):
            out.pop(entry_key(event.entry), None)
    return out


def durable_trials(records: Sequence[QueueRecord]) -> dict[tuple[str, str, str], tuple[str, ...]]:
    """(entry key, head, target) -> the paths a trial merge of that head onto that target left
    conflicted, () when clean (queue-overlap-authority R5, R6), from *records*."""
    return {
        (entry_key(e.entry), e.head, e.target): tuple(e.paths)
        for e in _events(records)
        if isinstance(e, QueueTrialEvent)
    }


def tried(records: Sequence[QueueRecord]) -> set[tuple[str, str]]:
    """Every (head, target) a trial ran on: each is tried once (R5)."""
    return {(head, target) for (_k, head, target) in durable_trials(records)}


PROOF = "proof:"
PROVEN = "proven:"
RERUN = "rerun:"
"""What a `queue_wait` that is not a push's waits on, before its sha (super-fr#2081, #1816): a
proof of the combination's tree, or of the release on it, that could not be made; that proof
made after all (which ends the wait); and cancelled CI asked to run again. Each has a clock of
its own (review d-r7, d-r9)."""
PUSHED = "pushed:"
"""Before the sha of a slot commit whose push went through only later: not a wait, but the time
of that push (`late_pushes`)."""
UNREAD = "timeout-unread:"
READ = "timeout-read:"
"""Before the commit CI tested (spec 2026-12-batch-ci-reliability R17): whether its red CI is a
confirmed timeout could not be read, from that time on; and it could be read again, or the slot
did not ask (which ends that wait, so a later unread spell has a clock of its own). The driver
writes both after its slot reads, under `--yes` only (`read_slots`' *waits*)."""


def check_waits(records: Sequence[QueueRecord]) -> dict[str, datetime]:
    """Landing tip sha -> when its push first waited on a check the default branch requires
    (gh#1905), and `PROOF`, `RERUN` or `UNREAD` and a sha -> when that wait began. A landing or
    a halt ends every wait: a later wait on the same sha starts its clock again. `PROVEN` ends a
    `PROOF` wait and `READ` an `UNREAD` one; an `UNREAD` wait also ends when its slot no longer
    stands (a train's end, its slot lost)."""
    out: dict[str, datetime] = {}
    for event in _events(records):
        if isinstance(event, QueueWaitEvent) and event.sha.startswith(PROVEN):
            out.pop(PROOF + event.sha.removeprefix(PROVEN), None)
        elif isinstance(event, QueueWaitEvent) and event.sha.startswith(READ):
            out.pop(UNREAD + event.sha.removeprefix(READ), None)
        elif isinstance(event, QueueWaitEvent) and not event.sha.startswith(PUSHED):
            out.setdefault(event.sha, event.at)
        elif isinstance(event, QueueLandEvent | QueueHaltEvent):
            out.clear()
        elif isinstance(event, QueueTrainEndEvent):  # nothing stands between trains
            out = {k: v for k, v in out.items() if not k.startswith(UNREAD)}
        elif isinstance(event, QueueSlotLostEvent):
            out.pop(UNREAD + event.sha, None)
    return out


def late_pushes(record: QueueRecord) -> dict[str, datetime]:
    """Slot commit -> when `resume` pushed it: no CI could report on it before that."""
    return {
        e.sha.removeprefix(PUSHED): e.at
        for e in record.events
        if isinstance(e, QueueWaitEvent) and e.sha.startswith(PUSHED)
    }


def read_back_done(record: QueueRecord, land: QueueLandEvent) -> bool:
    """Whether every PR of *land* already read merged: a `queue_merged` at its `main`, after
    it (l-errors-r3)."""
    return any(
        isinstance(e, QueueMergedEvent) and e.main == land.main and e.at >= land.at
        for e in record.events
    )
