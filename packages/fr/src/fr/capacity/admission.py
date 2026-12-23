"""Who gets a slot now, and why the others wait. Pure: the clock and the host come in.

`decide` and `queue` share one walk over the waiters, oldest first, so what a caller is told
and what `fr hosts capacity` shows never disagree.
"""

from __future__ import annotations

import secrets
from collections.abc import Sequence
from datetime import datetime, timedelta

from fr.capacity.model import (
    Admission,
    Container,
    Holder,
    Ledger,
    Request,
    Sample,
    SessionRef,
    Slots,
    Unread,
    WaitCause,
    Waiter,
)

LOAD_LIMIT = 1.5
"""No new session while the 5-minute load average is above this, per CPU."""
MEMORY_FLOOR = 0.15
"""No new session while less than this fraction of memory is available."""
WAITER_WINDOW = timedelta(minutes=15)
"""A waiter that has not asked again within this has left the queue."""
GIB = 1024**3


def container_limit(container: Container) -> int:
    """One container session per CPU and per GiB of the runtime, whichever is fewer, at least 1."""
    return max(1, min(container.cpus, container.memory // GIB))


def label(session: SessionRef) -> str:
    return f"{session.runner} {session.item}"


def sample_notes(sample: Sample) -> tuple[str, ...]:
    """One note per sample that could not be read."""
    readings = (("load", sample.load), ("memory", sample.memory), ("container", sample.container))
    return tuple(
        f"{name} sample unreadable ({value.reason}); it limits nothing"
        for name, value in readings
        if isinstance(value, Unread)
    )


def busy_reason(sample: Sample) -> str | None:
    """Why the host takes no new session now, or None."""
    if not isinstance(sample.load, Unread) and sample.load > LOAD_LIMIT:
        return f"the host is busy: load {sample.load:.2f} per CPU is above {LOAD_LIMIT}"
    if not isinstance(sample.memory, Unread) and sample.memory < MEMORY_FLOOR:
        return (
            f"the host is busy: {sample.memory:.0%} of memory is available, "
            f"under {MEMORY_FLOOR:.0%}"
        )
    return None


Verdict = tuple[WaitCause, str] | None
"""None: a slot is free for this waiter now. Otherwise what holds it back, and why."""


def _walk(
    waiters: Sequence[Waiter], holders: Sequence[Holder], slots: Slots, sample: Sample
) -> list[tuple[Waiter, Verdict]]:
    """Give each waiter, oldest first, a free slot when one fits it (R4, R6, R7)."""
    busy = busy_reason(sample)
    free = slots.count - len(holders)
    limit = container_limit(sample.container) if isinstance(sample.container, Container) else None
    container_free = None if limit is None else limit - sum(h.container for h in holders)
    taker: Waiter | None = None
    container_taker: Waiter | None = None
    out: list[tuple[Waiter, Verdict]] = []
    for waiter in waiters:
        if busy:
            out.append((waiter, ("busy", busy)))
        elif waiter.container and container_free is not None and container_free <= 0:
            reason = (
                f"waits behind {label(container_taker.session)}, which has waited longer"
                if container_taker
                else f"the container runtime takes {limit} session(s) and all are held"
            )
            out.append((waiter, ("container", reason)))
        elif free <= 0:
            reason = (
                f"waits behind {label(taker.session)}, which has waited longer"
                if taker
                else f"all {slots.count} slot(s) are held"
            )
            out.append((waiter, ("slots", reason)))
        else:
            free -= 1
            taker = waiter
            if waiter.container and container_free is not None:
                container_free -= 1
                container_taker = waiter
            out.append((waiter, None))
    return out


def _live(waiters: Sequence[Waiter], now: datetime) -> list[Waiter]:
    return [w for w in waiters if now - w.renewed_at < WAITER_WINDOW]


def queue(ledger: Ledger, slots: Slots, sample: Sample, now: datetime) -> list[tuple[Waiter, str]]:
    """Every waiter still in the queue, oldest first, with what holds it back."""
    walked = _walk(
        sorted(_live(ledger.waiters, now), key=lambda w: w.since), ledger.holders, slots, sample
    )
    return [
        (w, "a slot is free; it is taken when this caller asks again" if v is None else v[1])
        for w, v in walked
    ]


def decide(
    ledger: Ledger, request: Request, slots: Slots, sample: Sample, now: datetime
) -> tuple[Admission, Ledger]:
    """Reserve, hold or wait, and the ledger after it (R2, R4)."""
    notes = sample_notes(sample)
    held = next((h for h in ledger.holders if h.session == request.session), None)
    if held is not None:
        reason = (
            f"{label(request.session)} already has a slot, reserved "
            f"{held.reserved_at.isoformat()}: do not launch it again"
        )
        return Admission("held", reason, notes, holder=held), ledger
    live = _live(ledger.waiters, now)
    mine = next((w for w in live if w.session == request.session), None)
    me = Waiter(
        session=request.session,
        container=request.container,
        owner=request.owner,
        since=mine.since if mine else now,
        renewed_at=now,
    )
    others = [w for w in live if w.session != request.session]
    order = sorted([*others, me], key=lambda w: w.since)
    verdict = next(v for w, v in _walk(order, ledger.holders, slots, sample) if w is me)
    if verdict is not None:
        cause, reason = verdict
        return Admission("wait", reason, notes, cause=cause), Ledger(
            holders=ledger.holders, waiters=tuple(order)
        )
    holder = Holder(
        session=request.session,
        container=request.container,
        owner=request.owner,
        place=request.place,
        token=secrets.token_hex(16),
        reserved_at=now,
    )
    reason = f"{label(request.session)} reserved slot {len(ledger.holders) + 1} of {slots.count}"
    return Admission("reserved", reason, notes, holder=holder), Ledger(
        holders=(*ledger.holders, holder), waiters=tuple(others)
    )
