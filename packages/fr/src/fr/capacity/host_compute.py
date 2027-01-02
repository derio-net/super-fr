"""The `HostCompute` port and its file adapter: CPUs in `compute.json` beside `capacity.json`,
changed only under the same lock (spec 2026-12-batch-compute-admission R1, R5, R6, R8-R10, R12).

Each hold and each waiter has a lock file `compute/<id>.lock`, created and locked under the
ledger lock before the caller writes itself into the file. The descriptor is inheritable, so
the command and every child that keeps it hold the lock until the last of them is gone.

    claim(ask)
      repeat until granted, refused or waited out:
        ledger lock:  drop waiters whose lock is free; decide; write
                      unless a hold's lock is not held: then, before deciding,
        no lock:      read the processes, twice
        ledger lock:  free the holds with no process and no nested hold; decide; write

A hold whose lock is not held is judged before anything is decided, so a command is never given
less because of one that ended. A hold that stays so (its workers live on, its command ran in a
container, its lock file is missing) has every round read the processes again; a waiter is told
of each one in its way that fr cannot judge, and how to release it.

A waiter asks again after 3 seconds, less often the longer it waits, up to every 10, each time
with a random part. Once a claim has its lock file, a ledger lock that is busy or cannot be
confirmed is no error but the reason of that round: the waiter tries again in its next one,
leaving the lock to a session that reserves.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import math
import os
import random
import re
import secrets
import shlex
import time
from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from fr.capacity.alive import Alive, LockState, Processes, judge, lock_state, read_processes
from fr.capacity.compute import (
    ComputeAdmission,
    ComputeCause,
    ComputeLimits,
    compute_queue,
    decide_compute,
    describe,
    leave,
    on_budget,
    parent_of,
    reading_notes,
)
from fr.capacity.compute_config import Budget, read_budget
from fr.capacity.host import read_container, read_memory
from fr.capacity.ledger import ledger_dir
from fr.capacity.model import (
    CapacityError,
    ComputeAsk,
    ComputeLedger,
    ComputeWaiter,
    Container,
    Hold,
    Unread,
)
from fr.capacity.parallel import tool_env
from fr.capacity.store import LockBusy, LockUnconfirmed, Store
from fr.capacity.use import Use, blind
from fr.capacity.use_file import read_use, use_json, use_lock
from fr.file_lock import (
    FileLockError,
    exclusive_file_lock,
    open_existing_lock_file,
    open_lock_file,
)

WAIT_DEFAULT = 1800.0
"""How long a caller waits without `--wait` or `FR_COMPUTE_WAIT`: 30 minutes."""
WAITED_OUT = 75
"""The exit code of a command whose wait ran out, having run nothing."""
FIRST_INTERVAL = 3.0
LAST_INTERVAL = 10.0
GROWTH = 1.3
JITTER = 0.25
REPORT_EVERY = 60.0
LOCKS = "compute"
_ID = re.compile(r"cpu-[0-9a-f]{16}")

Reader = Callable[[], Processes | Unread]


@dataclass(frozen=True)
class Grant:
    """CPUs granted to one command: the hold, its lock's inheritable descriptor, and the
    variables its command gets (`FR_COMPUTE_HOLD` with the chain, `FR_COMPUTE_CPUS`)."""

    hold: Hold
    fd: int
    env: Mapping[str, str]


@dataclass(frozen=True)
class Claimed:
    """How a claim ended: `granted` with its grant, `refused` at once, or `waited-out`."""

    state: Literal["granted", "refused", "waited-out"]
    reason: str
    notes: tuple[str, ...] = ()
    grant: Grant | None = None


class Killed(BaseException):  # noqa: N818 - reads as what happened to the caller
    """Raised by a caller's handler of a signal that ends it, *number*. A claim it ends frees
    a grant, and keeps the caller's place in the queue, as that of a process killed outright."""

    def __init__(self, number: int) -> None:
        super().__init__(number)
        self.number = number


class NotGranted(Exception):  # noqa: N818 - reads as what happened to the claim
    """A claim that got no CPUs, refused at once or, with *waited_out*, after its wait."""

    def __init__(self, message: str, *, waited_out: bool) -> None:
        super().__init__(message)
        self.waited_out = waited_out


@dataclass(frozen=True)
class Released:
    """A released hold: `released` by the operator, or `ended`, found so when asked."""

    hold: Hold
    how: Literal["released", "ended"]


class ReleaseRefused(Exception):  # noqa: N818 - reads as what happened to the release
    """The hold is absent, still runs, or holds nested ones; the message says which."""


@dataclass(frozen=True)
class ComputeSnapshot:
    """The holds with what is left of each, the queue with what holds each waiter back, and
    the holds freed now (from `look`: those the next caller would free). *locks* is the
    directory of the lock files; *use* what each hold uses (spec
    2027-01-batch-custom-compute-budget R12)."""

    taken_at: datetime
    locks: Path
    limits: ComputeLimits
    memory: float | Unread
    holds: tuple[Hold, ...]
    alive: Mapping[str, Alive]
    queue: tuple[tuple[ComputeWaiter, ComputeCause | None, str], ...]
    freed: tuple[Hold, ...] = ()
    notes: tuple[str, ...] = field(default=())
    use: Mapping[str, Use] = field(default_factory=dict)

    @staticmethod
    def release_command(hold: Hold) -> str:
        return f"fr hosts release {hold.id} --yes"

    def releasable(self, hold_id: str) -> Released:
        """What a release of *hold_id* does: free it, or find that it ended already. One that
        is absent, still runs or holds nested ones is `ReleaseRefused`."""
        hold = next((h for h in self.holds if h.id == hold_id), None)
        if hold is None:
            ended = next((h for h in self.freed if h.id == hold_id), None)
            if ended is not None:
                return Released(ended, "ended")
            raise ReleaseRefused(f"no CPU reservation {hold_id} is held")
        nested = [h.id for h in self.holds if h.parent == hold_id]
        if nested:
            raise ReleaseRefused(
                f"{hold_id} holds reservations nested in it: release {', '.join(nested)} first"
            )
        alive = self.alive[hold_id]
        if alive.state == "running":
            named = f"processes {', '.join(map(str, alive.pids))}" if alive.pids else "a process"
            lock = shlex.quote(str(self.locks / f"{hold_id}.lock"))
            raise ReleaseRefused(
                f"{hold_id} still runs ({alive.reason}): {named}; `lsof {lock}` names those that "
                f"hold its lock, and others that closed their files show "
                f"`FR_COMPUTE_HOLD=…{hold_id}` in `ps -Eww -axo pid=,command=` (macOS) or "
                "/proc/<pid>/environ (Linux)"
            )
        return Released(hold, "released")


class HostCompute(Protocol):
    def claim(self, ask: ComputeAsk, wait: float, report: Callable[[str], None]) -> Claimed:
        """Ask for CPUs and wait up to *wait* seconds, saying why on *report*."""
        ...

    def settle(self) -> ComputeSnapshot:
        """Free the ended holds and the gone waiters, and return what is left."""
        ...

    def look(self) -> ComputeSnapshot:
        """What `settle` would return, with the ledger left as it is."""
        ...

    def release(self, hold_id: str) -> Released:
        """Free a hold fr cannot judge, the operator's release."""
        ...

    def returned(self, grant: Grant) -> None:
        """The `--container` command of *grant* returned, or nothing was started on it: free
        it."""
        ...

    def end(self, grant: Grant) -> None:
        """The program that claimed *grant* for itself is done with it."""
        ...


def wait_seconds(given: float | None, env: Mapping[str, str]) -> float:
    """`--wait`, else `FR_COMPUTE_WAIT`, else 30 minutes; a finite number of at least 0."""
    name, value = "--wait", given
    text = env.get("FR_COMPUTE_WAIT")
    if value is None:
        if text is None:
            return WAIT_DEFAULT
        name = "FR_COMPUTE_WAIT"
        with contextlib.suppress(ValueError):
            value = float(text)
    if value is None or not math.isfinite(value) or value < 0:
        shown = text if given is None else given
        raise CapacityError(f"{name}={shown!r} is no number of seconds of at least 0")
    return value


def working_directory() -> str:
    """This process's directory; a `CapacityError` when it is gone."""
    try:
        return os.getcwd()
    except OSError as exc:
        raise CapacityError(
            f"the working directory cannot be read ({exc.strerror}): change to one that exists"
        ) from exc


def _writable(text: str) -> str:
    """*text* as the ledger can hold it: what is not UTF-8 in it replaced."""
    return text.encode("utf-8", "replace").decode("utf-8")


def ask_for(
    argv: Sequence[str],
    env: Mapping[str, str],
    directory: str,
    *,
    command: str,
    tool: str | None,
    asked: int,
    lowerable: bool,
    workers: int | None,
    least: int | None = None,
    container: bool = False,
    own: bool = False,
) -> ComputeAsk:
    """What the command line *argv* in *directory*, started with *env*, asks for: a new id, the
    reservations around it, and the hash by which it takes its place in the queue back."""
    chain = ids_in(env.get("FR_COMPUTE_HOLD", ""))
    outer = env.get("FR_COMPUTE_CPUS", "")
    return ComputeAsk(
        id=f"cpu-{secrets.token_hex(8)}",
        chain=chain,
        command=_writable(command),
        tool=tool,
        directory=_writable(directory),
        key=hashlib.sha256(
            "\0".join([directory, *argv]).encode("utf-8", "surrogatepass")
        ).hexdigest(),
        asked=asked,
        least=least,
        lowerable=lowerable,
        workers=workers,
        container=container,
        own=own,
        outer_cpus=int(outer) if chain and outer.isdigit() and int(outer) >= 1 else None,
    )


def take(
    cap: HostCompute, ask: ComputeAsk, wait: float, say: Callable[[str], None]
) -> tuple[Grant, str]:
    """The grant of *ask* and the line that says it, every wait and unread reading told on
    *say*; `NotGranted` when there is none. A *say* or a signal that ends it frees the grant."""
    claimed: Claimed | None = None
    try:
        claimed = cap.claim(ask, wait, report=lambda why: say(f"waiting: {why}"))
        for note in claimed.notes:
            say(note)
        if claimed.state == "refused":
            raise NotGranted(f"refused: {claimed.reason}", waited_out=False)
        if claimed.grant is None:
            raise NotGranted(
                f"waited {wait:g} s, and the command did not start: {claimed.reason}",
                waited_out=True,
            )
        return claimed.grant, f"{claimed.grant.hold.id}: {claimed.reason}"
    except BaseException:
        if claimed is not None and claimed.grant is not None:
            with contextlib.suppress(CapacityError):
                cap.returned(claimed.grant)
        raise


def granted_env(env: Mapping[str, str], grant: Grant) -> dict[str, str]:
    """*env* for what runs on *grant*: its reservation, and the count for every tool."""
    return {**tool_env(env, grant.hold.granted), **grant.env}


def _boxed(ask: ComputeAsk | None, ledger: ComputeLedger) -> bool:
    """Whether *ask* or a command in *ledger* runs in a container."""
    return (
        (ask is not None and ask.container)
        or any(w.container for w in ledger.waiters)
        or any(h.container for h in ledger.holds)
    )


def _stuck(ask: ComputeAsk, ledger: ComputeLedger, alive: Mapping[str, Alive]) -> tuple[str, ...]:
    """The holds in *ask*'s way that fr cannot judge, each with the reason and its release:
    those of the pool it draws from, those that keep an ended one of that pool by being nested
    in it, and for a container command those in the container runtime."""
    parent = parent_of(ask, ledger.holds)
    ahead = (
        on_budget(ledger.holds)
        if parent is None
        else [h for h in ledger.holds if h.parent == parent.id]
    )
    if ask.container:
        ahead += [h for h in ledger.holds if h.container]
    found: dict[str, Hold] = {}
    while ahead:
        hold = ahead.pop(0)
        if alive[hold.id].state == "unknown":
            found[hold.id] = hold
        ahead += [h for h in ledger.holds if h.id in alive[hold.id].nested]
    return tuple(
        f"{describe(h)} holds {h.granted} CPUs and fr cannot tell whether it still runs: "
        f"{alive[h.id].reason}; if its command is over, `{ComputeSnapshot.release_command(h)}`"
        for h in found.values()
    )


def _unlink_free(path: Path) -> bool:
    """Remove the lock file *path* while holding its lock, so a live one's never is; whether
    it is gone."""
    try:
        fd = open_existing_lock_file(path)
    except FileNotFoundError:
        return True
    except FileLockError, OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return False
    try:
        path.unlink(missing_ok=True)
    finally:
        os.close(fd)
    return True


class FileHostCompute:
    """`compute.json` in *root*, changed only under `capacity.lock`."""

    def __init__(
        self,
        root: Path,
        budget: Callable[[], Budget],
        container: Callable[[], int | Unread],
        memory: Callable[[], float | Unread],
        processes: Reader,
        clock: Callable[[], datetime],
        sleep: Callable[[float], None],
        monotonic: Callable[[], float] = time.monotonic,
        rand: Callable[[], float] = random.random,
    ) -> None:
        # the lock is this module's name when built, so a test replaces it
        self._store = Store(
            root,
            "compute.json",
            ComputeLedger,
            "compute ledger",
            "its commands",
            sleep,
            lock=exclusive_file_lock,
        )
        self._locks = root / LOCKS
        self._budget = budget
        self._container = container
        self._memory = memory
        self._processes = processes
        self._clock = clock
        self._sleep = sleep
        self._monotonic = monotonic
        self._rand = rand

    def _lock_of(self, item_id: str) -> Path:
        return self._locks / f"{item_id}.lock"

    # -- the parts of a round, each under the ledger lock --------------------------------------

    def _drop_gone(self, ledger: ComputeLedger, now: datetime, keep: str | None) -> ComputeLedger:
        """*ledger* without the waiters whose lock is free or missing: they hold no CPUs."""
        gone = {
            w.id
            for w in ledger.waiters
            if w.id != keep and lock_state(self._lock_of(w.id)) != "held"
        }
        return leave(ledger, gone, now)

    def _sweep(self, ledger: ComputeLedger) -> None:
        """Remove the lock files no hold or waiter of the written *ledger* has and whose lock is
        free: those of ended holds, of gone waiters, and of callers that ended before they wrote
        themselves in; and the use files of ended holds. A live one's never is."""
        known = {h.id for h in ledger.holds} | {w.id for w in ledger.waiters}
        try:
            names = os.listdir(self._locks)
        except OSError:
            return
        for name in names:
            item, _, kind = name.removeprefix(".").partition(".")
            if item in known:
                continue
            if kind in ("lock", "use.lock") and not name.startswith("."):
                _unlink_free(self._locks / name)
            elif kind == "use.json" or (name.startswith(".") and kind.startswith("use.json.")):
                with contextlib.suppress(OSError):  # and the one a killed helper was writing
                    (self._locks / name).unlink()

    def _use(self, hold: Hold, holds: Sequence[Hold], now: datetime) -> Use:
        """What *hold* uses: its helper's file; for a hold nothing measures, the nearest outer
        hold that had a helper, named only while that helper lives."""
        if hold.container:
            return Use("unknown", "it was started with --container, and fr does not measure it")
        use = read_use(self._locks, hold.id, now)
        if use is None:
            by_id = {h.id: h for h in holds}
            outer = by_id.get(hold.parent) if hold.parent else None
            while outer is not None:
                if lock_state(use_lock(self._locks, outer.id)) == "held":
                    return Use("unknown", f"it is measured in {outer.id}", measured_in=outer.id)
                if use_json(self._locks, outer.id).exists():
                    return Use("unknown", f"the helper of {outer.id}, which measured it, is gone")
                outer = by_id.get(outer.parent) if outer.parent else None
            return Use("unknown", "nothing measures it")
        unseen = blind(frozenset(), hold.id, holds)
        if unseen is not None and use.state != "over":
            return Use("unknown", unseen)
        return use

    def _free(
        self,
        ledger: ComputeLedger,
        asked: Set[str],
        readings: Sequence[Processes | Unread],
    ) -> tuple[ComputeLedger, tuple[Hold, ...], dict[str, Alive]]:
        """*ledger* without the holds that ended, judged on *readings* taken about *asked*: a
        hold that was not asked about is judged by its lock alone."""
        alive: dict[str, Alive] = {}
        locks: dict[str, LockState] = {h.id: lock_state(self._lock_of(h.id)) for h in ledger.holds}
        gone: set[str] = set()
        changed = True
        while changed:  # until nothing more ends: a hold nested in one is judged first
            changed = False
            for hold in ledger.holds:
                if hold.id in gone:
                    continue
                nested = tuple(
                    h.id for h in ledger.holds if h.parent == hold.id and h.id not in gone
                )
                verdict = self._judge(hold, locks[hold.id], asked, readings, nested)
                alive[hold.id] = verdict
                if verdict.state == "ended":
                    gone.add(hold.id)
                    changed = True
        if not gone:
            return ledger, (), alive
        for hold_id in gone:
            alive.pop(hold_id)
        ended = tuple(h for h in ledger.holds if h.id in gone)
        kept = tuple(h for h in ledger.holds if h.id not in gone)
        return ledger.model_copy(update={"holds": kept}), ended, alive

    @staticmethod
    def _judge(
        hold: Hold,
        lock: LockState,
        asked: Set[str],
        readings: Sequence[Processes | Unread],
        nested: Sequence[str],
    ) -> Alive:
        """*hold* judged by *readings* only when its lock was seen not held under the ledger
        lock before they were taken: one whose lock was freed later is judged on the next
        look."""
        if hold.id in asked or lock == "held":  # a held lock ends nothing
            return judge(hold, lock, readings, nested)
        if lock == "free" and not hold.returned and not nested:
            return Alive("running", "its lock was freed after its processes were read")
        return judge(hold, lock, (), nested)

    def _runtime(self, ask: ComputeAsk | None, ledger: ComputeLedger) -> int | Unread:
        """The container runtime's CPUs, asked only when a command needs them: it is slow."""
        if _boxed(ask, ledger):
            return self._container()
        return Unread(reason="no command asks for it")

    def _readings(self) -> tuple[Processes | Unread, Processes | Unread]:
        """Two readings in a row, taken with the ledger lock free."""
        return self._processes(), self._processes()

    # -- claim ---------------------------------------------------------------------------------

    def claim(self, ask: ComputeAsk, wait: float, report: Callable[[str], None]) -> Claimed:
        container = self._runtime(ask, self._store.read())  # once; the budget every round
        start = self._monotonic()
        deadline = start + wait
        fd: int | None = None
        said, said_at, interval = "", start, FIRST_INTERVAL
        try:
            while True:
                limits = ComputeLimits(budget=self._budget(), container=container)
                first = fd is None
                try:
                    with self._store.locked(wait=first):
                        if fd is None:
                            fd = self._open(ask.id)
                        admission, maybe_ended = self._round(ask, limits)
                    if admission is None:
                        readings = self._readings()
                        with self._store.locked(wait=first):
                            admission = self._after_readings(ask, limits, maybe_ended, readings)
                except (LockBusy, LockUnconfirmed) as exc:
                    if fd is None:
                        raise
                    admission = ComputeAdmission("wait", str(exc))
                if admission.state != "wait":
                    return self._ended(ask, admission, fd)
                now = self._monotonic()
                if admission.reason != said or now - said_at >= REPORT_EVERY:
                    report(admission.reason)
                    said, said_at = admission.reason, now
                if now >= deadline:
                    break
                delay = min(LAST_INTERVAL, interval * (1 + JITTER * self._rand()))
                self._sleep(max(0.0, min(delay, deadline - now)))
                interval = min(LAST_INTERVAL, interval * GROWTH)
        except BaseException as exc:
            if fd is not None:
                self._abandon(ask, fd, keep_place=isinstance(exc, Killed))
            raise
        self._abandon(ask, fd)
        return Claimed("waited-out", admission.reason, admission.notes)

    def _open(self, ask_id: str) -> int:
        """The new lock file of *ask_id*, created and locked under the ledger lock."""
        try:
            fd = open_lock_file(self._lock_of(ask_id))
        except (FileLockError, OSError) as exc:
            raise CapacityError(
                f"the lock file {self._lock_of(ask_id)} cannot be made: {exc}"
            ) from exc
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(fd)
            raise CapacityError(
                f"the lock file {self._lock_of(ask_id)} cannot be locked: {exc}"
            ) from exc
        return fd

    def _round(
        self, ask: ComputeAsk, limits: ComputeLimits
    ) -> tuple[ComputeAdmission | None, set[str]]:
        """One decision under the lock; none, with the holds whose lock is not held, when there
        is one: those are judged first, on processes read with the ledger lock free."""
        current = self._store.read()
        maybe_ended = {h.id for h in current.holds if lock_state(self._lock_of(h.id)) != "held"}
        if maybe_ended:
            return None, maybe_ended
        now = self._clock()
        before = self._drop_gone(current, now, keep=ask.id)
        admission, ledger = decide_compute(before, ask, limits, self._memory(), now)
        self._write_if(ledger, current)
        return admission, maybe_ended

    def _after_readings(
        self,
        ask: ComputeAsk,
        limits: ComputeLimits,
        asked: Set[str],
        readings: Sequence[Processes | Unread],
    ) -> ComputeAdmission:
        now = self._clock()
        current = self._store.read()
        ledger = self._drop_gone(current, now, keep=ask.id)
        ledger, _, alive = self._free(ledger, asked, readings)
        admission, after = decide_compute(ledger, ask, limits, self._memory(), now)
        self._write_if(after, current)
        if admission.state == "wait":
            reason = "; ".join((admission.reason, *_stuck(ask, ledger, alive)))
            admission = replace(admission, reason=reason)
        return admission

    def _write_if(self, ledger: ComputeLedger, current: ComputeLedger) -> None:
        """Write *ledger* when it is not *current*, then remove the lock files it left."""
        if ledger != current:
            self._store.write(ledger)
            self._sweep(ledger)

    def _ended(self, ask: ComputeAsk, admission: ComputeAdmission, fd: int) -> Claimed:
        if admission.state == "refused" or admission.hold is None:
            self._drop_lock(ask.id, fd)
            return Claimed("refused", admission.reason, admission.notes)
        hold = admission.hold
        os.set_inheritable(fd, True)
        env = {
            "FR_COMPUTE_HOLD": ",".join((*ask.chain, ask.id)),
            "FR_COMPUTE_CPUS": str(hold.granted),
        }
        return Claimed("granted", admission.reason, admission.notes, Grant(hold, fd, env))

    def _abandon(self, ask: ComputeAsk, fd: int, *, keep_place: bool = False) -> None:
        """Give up a claim: drop its id from the waiters (its place remembered with
        *keep_place*) and the holds, and its lock file once that was written. When it cannot
        be written the file stays: a free lock with no process ends a hold by itself, a
        missing one would leave it unknown."""
        written = False
        with contextlib.suppress(CapacityError):
            with self._store.locked():
                current = self._store.read()
                after = leave(current, {ask.id}, self._clock()) if keep_place else current
                after = after.model_copy(
                    update={
                        "waiters": tuple(w for w in after.waiters if w.id != ask.id),
                        "holds": tuple(h for h in after.holds if h.id != ask.id),
                    }
                )
                if after != current:
                    self._store.write(after)
                written = True
        if written:
            self._drop_lock(ask.id, fd)
        else:
            os.close(fd)

    def _drop_lock(self, item_id: str, fd: int) -> None:
        with contextlib.suppress(OSError):
            self._lock_of(item_id).unlink()
        os.close(fd)

    # -- settle, look, release -----------------------------------------------------------------

    def settle(self) -> ComputeSnapshot:
        return self._settle(write=True)

    def look(self) -> ComputeSnapshot:
        return self._settle(write=False)

    def _settle(self, *, write: bool) -> ComputeSnapshot:
        with self._store.locked():
            seen = self._store.read()
            # only a hold whose lock is not held now may end on the readings that follow
            asked = {h.id for h in seen.holds if lock_state(self._lock_of(h.id)) != "held"}
        limits = ComputeLimits(budget=self._budget(), container=self._runtime(None, seen))
        memory = self._memory()
        readings = self._readings() if seen.holds else ()  # also to name the processes
        with self._store.locked():
            current = self._store.read()
            ledger = self._drop_gone(current, self._clock(), keep=None)
            after, freed, alive = self._free(ledger, asked, readings)
            if write:
                if after != current:
                    self._store.write(after)
                self._sweep(after)  # also the files of callers that never wrote themselves in
        now = self._clock()
        return ComputeSnapshot(
            taken_at=now,
            locks=self._locks,
            limits=limits,
            memory=memory,
            holds=after.holds,
            alive=alive,
            queue=tuple(compute_queue(after, limits, memory)),
            freed=freed,
            notes=reading_notes(limits, memory, boxed=_boxed(None, after)),
            use={h.id: self._use(h, after.holds, now) for h in after.holds},
        )

    def release(self, hold_id: str) -> Released:
        found = self.settle().releasable(hold_id)
        if found.how == "ended":
            return found
        with self._store.locked():
            current = self._store.read()
            if found.hold not in current.holds or any(h.parent == hold_id for h in current.holds):
                raise ReleaseRefused(f"{hold_id} changed meanwhile: ask again")
            self._store.write(
                current.model_copy(
                    update={"holds": tuple(h for h in current.holds if h.id != hold_id)}
                )
            )
            _unlink_free(self._lock_of(hold_id))
        return found

    def returned(self, grant: Grant) -> None:
        """Free the hold of a `--container` command that returned, or of one that never
        started; while holds nested in it still run, mark it returned instead, so it ends with
        them."""
        try:
            with self._store.locked():
                current = self._store.read()
                hold_id = grant.hold.id
                if any(h.parent == hold_id for h in current.holds):
                    holds = tuple(
                        h.model_copy(update={"returned": True}) if h.id == hold_id else h
                        for h in current.holds
                    )
                    self._write_if(current.model_copy(update={"holds": holds}), current)
                    return
                after = current.model_copy(
                    update={"holds": tuple(h for h in current.holds if h.id != hold_id)}
                )
                self._write_if(after, current)
                with contextlib.suppress(OSError):
                    self._lock_of(hold_id).unlink()
        finally:
            os.close(grant.fd)

    def end(self, grant: Grant) -> None:
        """Drop the lock of a program that claimed for itself, and free its CPUs now when
        nothing it started is left. Otherwise, and when the ledger cannot be used, the
        reservation is judged like any other the next time CPUs are asked for."""
        os.close(grant.fd)
        with contextlib.suppress(CapacityError):
            self.settle()


def _container_cpus() -> int | Unread:
    got = read_container()
    return got.cpus if isinstance(got, Container) else got


def _now() -> datetime:
    return datetime.now(UTC)


def host_compute(root: Path | None = None) -> FileHostCompute:
    """This host's CPU ledger with the real readers: the one builder for every caller."""
    return FileHostCompute(
        root or ledger_dir(),
        budget=read_budget,
        container=_container_cpus,
        memory=read_memory,
        processes=read_processes,
        clock=_now,
        sleep=time.sleep,
    )


def ids_in(chain: str) -> tuple[str, ...]:
    """The well-formed ids of an `FR_COMPUTE_HOLD` value, outermost first."""
    return tuple(i for i in chain.split(",") if _ID.fullmatch(i))
