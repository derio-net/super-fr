"""Who gets how many CPUs now, and why the others wait (spec 2026-12-batch-compute-admission
R5-R8, R10). Pure: the clock, the memory reading and the limits come in.

`decide_compute` and `compute_queue` share one walk over the waiters, oldest first, so what a
caller is told and what `fr hosts capacity` shows never disagree. A request draws from a pool:
the host's budget, or the grant of the hold it was started inside (the last id of its chain
that is in the file). Each pool queues its own waiters, and no later one passes an earlier one,
except past a waiter that only the container runtime holds back.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from fr.capacity.admission import MEMORY_FLOOR
from fr.capacity.compute_config import Budget
from fr.capacity.model import ComputeAsk, ComputeLedger, ComputeWaiter, Hold, LeftWaiter, Unread

LEFT_WINDOW = timedelta(minutes=10)
"""A waiter whose process is gone keeps its place this long for the same command."""
OWN_TOOL = "pytest"
"""The tool whose claim inside a hold of its own may take that hold's workers as its own."""

ComputeCause = Literal["budget", "container", "memory", "outer", "earlier"]


@dataclass(frozen=True)
class ComputeLimits:
    """The budget and the share, and the container runtime's own CPUs."""

    budget: Budget
    container: int | Unread


@dataclass(frozen=True)
class ComputeAdmission:
    """The answer to a request. `hold` is the grant; `cause` says what a `wait` waits for;
    `notes` name every reading that could not be taken."""

    state: Literal["granted", "wait", "refused"]
    reason: str
    notes: tuple[str, ...] = ()
    hold: Hold | None = None
    cause: ComputeCause | None = None


@dataclass(frozen=True)
class _Bound:
    """The most a request may get in its pool, and the setting that says so."""

    cpus: int
    limit: str


@dataclass
class _Pool:
    """One pool while the waiters are walked: what is held in it, whether a claim took the
    outer hold's workers as its own, and the first waiter that must go before the rest."""

    used: int
    own_taken: bool
    blocker: ComputeWaiter | None = None
    granted: int = 0


Verdict = int | tuple[ComputeCause, str]
"""The CPUs a waiter gets now, or what holds it back and why."""


def describe(ask: ComputeAsk | Hold) -> str:
    return f"{ask.id} ({ask.command})"


def parent_of(ask: ComputeAsk, holds: Iterable[Hold]) -> Hold | None:
    """The hold *ask* draws from: the last id of its chain that is in the file."""
    known = {h.id: h for h in holds}
    return next((known[i] for i in reversed(ask.chain) if i in known), None)


def _own(ask: ComputeAsk, parent: Hold, own_taken: bool) -> bool:
    """Whether *ask* is the one claim that takes *parent*'s own workers as its own: the first
    live one of pytest inside a pytest."""
    return ask.own and ask.tool == OWN_TOOL and parent.tool == OWN_TOOL and not own_taken


def _allowance(parent: Hold, own_taken: bool, ask: ComputeAsk) -> int:
    """What the commands inside *parent* may hold together, as *ask* sees it: its grant less
    the parent's own workers but the one each inner command runs in, all of it once one claim
    took those workers as its own."""
    if own_taken or _own(ask, parent, own_taken):
        return parent.granted
    return parent.granted - (parent.jobs - 1)


def _bound(ask: ComputeAsk, parent: Hold | None, own_taken: bool, limits: ComputeLimits) -> _Bound:
    """The most *ask* can ever get where it asks, and the limit that sets it."""
    if parent is not None:
        cpus = _allowance(parent, own_taken, ask)
        jobs = "" if cpus == parent.granted else f" less its {parent.jobs - 1} other jobs"
        return _Bound(
            cpus, f"the grant of the outer command {describe(parent)}, {parent.granted} CPUs{jobs}"
        )
    budget = limits.budget
    bounds = [
        _Bound(
            budget.per_command,
            f"the most one command gets, {budget.per_command} "
            f"(`per_command` in {budget.path}; now {budget.per_command_source})",
        )
    ]
    if ask.outer_cpus is not None:
        bounds.append(
            _Bound(
                ask.outer_cpus,
                f"the grant of the command it runs in, {ask.outer_cpus} (FR_COMPUTE_CPUS)",
            )
        )
    if ask.container and isinstance(limits.container, int):
        bounds.append(
            _Bound(
                limits.container, f"the container runtime's {limits.container} CPUs (docker info)"
            )
        )
    return min(bounds, key=lambda b: b.cpus)


def _range(ask: ComputeAsk, bound: _Bound, nested: bool) -> tuple[int, int]:
    """The least and the most *ask* takes: a count fr cannot lower whole, one it can cut to
    *bound* and needing half of that, rounded up, or only 1 inside a grant."""
    if not ask.lowerable and ask.least is None:
        return ask.asked, ask.asked
    most = min(ask.asked, bound.cpus)
    if ask.least is not None:
        return ask.least, most
    return (1 if nested else -(-most // 2)), most


def _children(holds: Sequence[Hold], parent: Hold) -> list[Hold]:
    return [h for h in holds if h.parent == parent.id]


def _wait(cause: ComputeCause, reason: str) -> Verdict:
    return cause, reason


def _walk(
    waiters: Sequence[ComputeWaiter],
    holds: Sequence[Hold],
    limits: ComputeLimits,
    memory: float | Unread,
) -> list[tuple[ComputeWaiter, Verdict]]:
    """Give each waiter, oldest first, what its pool has free once that is at least its least."""
    top = [h for h in holds if h.parent is None]
    pools: dict[str | None, _Pool] = {None: _Pool(sum(h.granted for h in top), False)}
    box = limits.container if isinstance(limits.container, int) else None
    box_free = 0 if box is None else box - sum(h.granted for h in top if h.container)
    low = None if isinstance(memory, Unread) or memory >= MEMORY_FLOOR else memory
    out: list[tuple[ComputeWaiter, Verdict]] = []
    for waiter in sorted(waiters, key=lambda w: w.since):
        parent = parent_of(waiter, holds)
        key = None if parent is None else parent.id
        if key not in pools and parent is not None:
            children = _children(holds, parent)
            pools[key] = _Pool(sum(c.granted for c in children), any(c.own for c in children))
        pool = pools[key]
        bound = _bound(waiter, parent, pool.own_taken, limits)
        least, most = _range(waiter, bound, parent is not None)
        if parent is None:
            free = limits.budget.budget - pool.used
        else:
            free = _allowance(parent, pool.own_taken, waiter) - pool.used
        boxed = parent is None and waiter.container and box is not None
        if least > bound.cpus:
            verdict = _wait("budget", f"needs {least} CPUs, above {bound.limit}")
        elif parent is None and low is not None and (top or pool.granted):
            pool.blocker = pool.blocker or waiter
            verdict = _wait(
                "memory",
                f"{low:.0%} of memory is available, under {MEMORY_FLOOR:.0%}, while another "
                "command holds CPUs",
            )
        elif pool.blocker is not None:
            verdict = _wait(
                "earlier", f"waits behind {describe(pool.blocker)}, which has waited longer"
            )
        elif boxed and box_free < least:
            verdict = _wait(
                "container",
                f"{max(box_free, 0)} of the container runtime's {box} CPUs are free, "
                f"and it needs {least}",
            )
        elif free < least:
            pool.blocker = waiter
            if parent is None:
                verdict = _wait(
                    "budget",
                    f"{max(free, 0)} of {limits.budget.budget} CPUs are free, and it needs {least}",
                )
            else:
                verdict = _wait(
                    "outer",
                    f"{max(free, 0)} CPUs of {describe(parent)} are free to the commands inside "
                    f"it, and it needs {least}",
                )
        else:
            got = min(most, free, box_free) if boxed else min(most, free)
            pool.used += got
            pool.granted += 1
            pool.own_taken = pool.own_taken or (
                parent is not None and _own(waiter, parent, pool.own_taken)
            )
            if boxed:
                box_free -= got
            verdict = got
        out.append((waiter, verdict))
    return out


def reading_notes(limits: ComputeLimits, memory: float | Unread, *, boxed: bool) -> tuple[str, ...]:
    """One note per reading that could not be taken; the container runtime's only when a
    command in a container is *boxed* in."""
    notes = []
    if isinstance(memory, Unread):
        notes.append(f"memory sample unreadable ({memory.reason}); it holds nothing back")
    if isinstance(limits.container, Unread) and boxed:
        notes.append(f"container runtime unreadable ({limits.container.reason}); it limits nothing")
    return tuple(notes)


def _kept(left: Sequence[LeftWaiter], now: datetime) -> list[LeftWaiter]:
    return [p for p in left if now - p.left_at < LEFT_WINDOW]


def leave(ledger: ComputeLedger, gone: set[str], now: datetime) -> ComputeLedger:
    """*ledger* without the waiters in *gone*, whose processes are gone; each place is kept
    for `LEFT_WINDOW`."""
    left = [w for w in ledger.waiters if w.id in gone]
    if not left:
        return ledger
    return ledger.model_copy(
        update={
            "waiters": tuple(w for w in ledger.waiters if w.id not in gone),
            "left": (
                *_kept(ledger.left, now),
                *(LeftWaiter(key=w.key, since=w.since, left_at=now) for w in left),
            ),
        }
    )


def compute_queue(
    ledger: ComputeLedger, limits: ComputeLimits, memory: float | Unread
) -> list[tuple[ComputeWaiter, ComputeCause | None, str]]:
    """Every waiter, oldest first, with what holds it back."""
    out: list[tuple[ComputeWaiter, ComputeCause | None, str]] = []
    for waiter, verdict in _walk(ledger.waiters, ledger.holds, limits, memory):
        if isinstance(verdict, int):
            out.append(
                (waiter, None, f"{verdict} CPUs are free for it; it takes them when it asks again")
            )
        else:
            out.append((waiter, verdict[0], verdict[1]))
    return out


def decide_compute(
    ledger: ComputeLedger,
    ask: ComputeAsk,
    limits: ComputeLimits,
    memory: float | Unread,
    now: datetime,
) -> tuple[ComputeAdmission, ComputeLedger]:
    """Grant, wait or refuse, and the ledger after it (R5-R8, R10)."""
    notes = reading_notes(limits, memory, boxed=ask.container)
    held = next((h for h in ledger.holds if h.id == ask.id), None)
    if held is not None:
        return ComputeAdmission(
            "granted", f"{ask.id} holds {held.granted} CPUs", notes, held
        ), ledger
    parent = parent_of(ask, ledger.holds)
    own_taken = parent is not None and any(c.own for c in _children(ledger.holds, parent))
    bound = _bound(ask, parent, own_taken, limits)
    least, _ = _range(ask, bound, parent is not None)
    if least > bound.cpus:
        reason = f"it needs at least {least} CPUs, above {bound.limit}: it would never be granted"
        return ComputeAdmission("refused", reason, notes), ledger.model_copy(
            update={"waiters": tuple(w for w in ledger.waiters if w.id != ask.id)}
        )
    mine = next((w for w in ledger.waiters if w.id == ask.id), None)
    left = _kept(ledger.left, now)
    place = None if mine else next((p for p in left if p.key == ask.key), None)
    since = mine.since if mine else place.since if place else now
    me = ComputeWaiter(**ask.model_dump(), since=since)
    others = [w for w in ledger.waiters if w.id != ask.id]
    if place is not None:
        left.remove(place)
    order = sorted([*others, me], key=lambda w: w.since)
    verdict = next(v for w, v in _walk(order, ledger.holds, limits, memory) if w is me)
    if not isinstance(verdict, int):
        cause, reason = verdict
        return ComputeAdmission("wait", reason, notes, cause=cause), ledger.model_copy(
            update={"waiters": tuple(order), "left": tuple(left)}
        )
    jobs = verdict if ask.workers is None else min(ask.workers, verdict)
    hold = Hold(
        id=ask.id,
        parent=None if parent is None else parent.id,
        command=ask.command,
        tool=ask.tool,
        directory=ask.directory,
        key=ask.key,
        asked=ask.asked,
        least=least,
        granted=verdict,
        jobs=jobs,
        container=ask.container,
        own=parent is not None and _own(ask, parent, own_taken),
        granted_at=now,
    )
    where = f"of {describe(parent)}'s {parent.granted}" if parent else f"of {limits.budget.budget}"
    reason = f"granted {verdict} CPUs {where} (asked {ask.asked}, least {least})"
    return ComputeAdmission("granted", reason, notes, hold), ledger.model_copy(
        update={
            "holds": (*ledger.holds, hold),
            "waiters": tuple(others),
            "left": tuple(left),
        }
    )
