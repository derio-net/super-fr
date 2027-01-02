"""The helper that measures one command started with `fr hosts run` (spec
2027-01-batch-custom-compute-budget R5, R9-R11, R13).

`start` runs in fr just before it becomes the command. It starts a fresh Python with this
module, whose first process forks and ends at once, and which fr collects, so the command never
has a child it did not start. The helper then registers for the end of fr's pid (`pidfd_open` on
Linux, by the system call itself where Python lacks it; `kqueue` on macOS), takes its own lock,
and only then writes one byte to a pipe: fr is still that pid while it waits, so the helper
never watches a stranger. fr waits at most 5 s. A helper that cannot do this writes why instead,
and fr says so and starts the command all the same.

    fr hosts run                         helper
      start ---------------------------> fork, the parent ends; register for the end of <pid>
      <--------------- ready -----------
      exec the command                    base line, then a reading every 10 s
                                          one line on stderr when use goes over, one when back
      ends ---------------------------->  let go of stderr; end when nothing of the hold is left

The helper holds nothing of fr's but a copy of its stderr, and never the reservation's lock. The
reservation's id comes through its stdin, so it is in neither its environment nor its arguments,
which every user of the host can read. Its own stderr is `/dev/null`, so nothing Python prints
reaches the command's, and nothing it starts inherits that copy. It never changes the flags of
stderr, writes at most 512 bytes in one write when `poll` says there is room, under a timer, and
drops a line it cannot write within a second. A second thread only waits for the end of the pid
and then points the copy at `/dev/null`, whatever the readings do; a write under way then ends
by its timer. It reads `compute.json` without the ledger's lock and frees nothing.
"""

from __future__ import annotations

import contextlib
import os
import select
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fr.capacity.alive import lock_state, without_variables
from fr.capacity.cpu_time import read_tree
from fr.capacity.host_compute import LOCKS
from fr.capacity.model import CapacityError, ComputeLedger, Hold, Unread
from fr.capacity.store import Store
from fr.capacity.use import READINGS, SHARE, Reading, Tree, Usage, Use, blind, safe_name
from fr.capacity.use_file import FAILED, hold_use_lock, use_json, use_lock, write_use

READY = b"\x01"
READY_WAIT = 5.0
WRITE_WAIT = 1.0
UNREAD = 3
"""Once the command's process ended, the helper ends after this many failed readings in a row."""

Ended = Literal["gone", "no lock file", "nothing left", "nothing readable"]
Holds = Callable[[], Sequence[Hold] | Unread | Ended]
"""The holds of the ledger, or why the helper ends: the reservation is gone, or its lock file
is missing."""


# -- fr's side ----------------------------------------------------------------------------------


def measured(root: Path, chain: Sequence[str]) -> bool:
    """Whether a reservation in *chain* has a live helper, which measures this one too."""
    return any(lock_state(use_lock(root / LOCKS, i)) == "held" for i in chain)


def start(root: Path, hold: str, granted: int, name: str, most: int, window: int) -> str | None:
    """Start the helper of *hold* for this process, which is about to become its command, and
    wait for it to be ready, at most 5 s; None when it is, else why not. *root* is the ledger's
    directory."""
    late = f"its helper was not ready within {READY_WAIT:g} s"
    shown = safe_name(name).replace("=", "?")
    deadline = time.monotonic() + READY_WAIT
    fds: list[int] = []
    try:
        read, write = os.pipe()
        fds += [read, write]
        err = os.dup(2)
        fds.append(err)
        argv = [str(a) for a in (root, os.getpid(), granted, shown, most, window, write, err)]
        child = subprocess.Popen(
            [sys.executable, "-P", "-m", "fr.capacity.watch", *argv],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            pass_fds=(write, err),
            start_new_session=True,
            env=without_variables(),
        )
        os.close(fds.pop())
        os.close(fds.pop())  # the helper's alone now: it reads as ended when the helper does
        try:
            child.communicate(hold.encode(), READY_WAIT)  # it forks and ends at once
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            return late
        poll = select.poll()  # `select` refuses a descriptor of 1024 or more
        poll.register(read, select.POLLIN)
        if not poll.poll(max(0.0, deadline - time.monotonic()) * 1000):
            return late
        said = os.read(read, 512)
        if said == READY:
            return None
        return said.decode("utf-8", "replace") or "its helper ended before it was ready"
    except OSError as exc:
        return f"its helper cannot be started: {_why(exc)}"
    finally:
        for fd in fds:
            os.close(fd)


def _why(exc: OSError) -> str:
    """What the system said, without the file it may name."""
    return exc.strerror or type(exc).__name__


# -- the helper ---------------------------------------------------------------------------------


PIDFD_OPEN = 434
"""The number of `pidfd_open` on every architecture Linux runs on."""


def _pidfd_open(pid: int) -> int:
    """`os.pidfd_open`, or the system call itself where Python was built without it (uv's own
    Python builds), close-on-exec as the kernel makes it. `OSError` when it fails."""
    if hasattr(os, "pidfd_open"):
        return int(os.pidfd_open(pid))
    try:
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        fd = int(libc.syscall(PIDFD_OPEN, ctypes.c_int(pid), ctypes.c_uint(0)))
    except (ImportError, AttributeError) as exc:
        raise OSError(f"pidfd_open cannot be called: {exc}") from exc
    if fd < 0:
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number))
    os.set_inheritable(fd, False)
    return fd


class EndOf:
    """The end of process *pid*, seen also before its parent collects it. `OSError` when it
    cannot be registered, or the process is gone already."""

    def __init__(self, pid: int) -> None:
        if sys.platform.startswith("linux"):
            self._fd = _pidfd_open(pid)
            self._kq: select.kqueue | None = None
        else:
            self._kq = select.kqueue()
            self._fd = self._kq.fileno()
            event = select.kevent(
                pid,
                filter=select.KQ_FILTER_PROC,
                flags=select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                fflags=select.KQ_NOTE_EXIT,
            )
            self._kq.control([event], 0, 0)

    def wait(self) -> None:
        """Wait until the process ended. Once: macOS tells it one time."""
        if self._kq is not None:
            self._kq.control(None, 1, None)
        else:
            poll = select.poll()
            poll.register(self._fd, select.POLLIN)
            poll.poll()


class _Blocked(Exception):  # noqa: N818 - reads as what happened to the write
    pass


def _blocked(_number: int, _frame: object) -> None:
    raise _Blocked


def say(line: str, out: int, ended: threading.Event) -> bool:
    """Write *line* to the command's stderr *out* in one write while the command runs, when
    `poll` says there is room and the write ends, all within a second; else drop it. Whether
    it was written whole."""
    if ended.is_set():
        return False
    data = line.encode()
    deadline = time.monotonic() + WRITE_WAIT
    poll = select.poll()
    poll.register(out, select.POLLOUT)
    events = poll.poll(WRITE_WAIT * 1000)
    broken = select.POLLERR | select.POLLHUP | select.POLLNVAL
    left = deadline - time.monotonic()
    if not events or events[0][1] & broken or ended.is_set() or left <= 0:
        return False
    before = signal.signal(signal.SIGALRM, _blocked)
    signal.setitimer(signal.ITIMER_REAL, left)
    try:
        written = os.write(out, data)  # after the end *out* is /dev/null, never the pipe
    except OSError, _Blocked:
        written = 0
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
    return written == len(data)


@dataclass
class Watch:
    """The readings of one hold until nothing of it is left. Everything it reads, waits on
    and writes comes in, so a test runs it on a made-up clock."""

    hold: str
    root: int
    granted: int
    name: str
    most: int
    window: int
    own: int
    read: Callable[[], Reading | Unread]
    holds: Holds
    wait: Callable[[float], bool]
    """Waits at most that long for the command's end; whether it ended."""
    sleep: Callable[[float], None]
    clock: Callable[[], float]
    say: Callable[[str], bool]
    """Writes a line to the command's stderr; whether it did, which it never does once the
    command's process ended."""
    record: Callable[[Use, float], None]
    """Writes the use, with the interval of the readings."""

    def run(self) -> Ended:
        tree = Tree(self.hold, self.root, self.own)
        now = self.clock()
        usage = Usage(self.hold, self.name, self.granted, most=self.most, window=self.window)
        base = self.window / READINGS
        interval, next_at, empty, unread, ended = base, now, 0, 0, False
        while True:
            pause = max(0.0, next_at - self.clock())
            if ended:
                self.sleep(pause)
            elif self.wait(pause):  # a reading at once when the command ends
                ended = True
            started = self.clock()
            reading = self.read()
            cost = self.clock() - started
            holds = self.holds()
            if isinstance(holds, str):
                return holds
            if isinstance(reading, Unread):
                unread += ended
                if unread >= UNREAD:
                    self.record(Use("unknown", f"{FAILED}: {reading.reason}"), interval)
                    return "nothing readable"
                usage.failed(started, reading.reason)
            else:
                unread = 0
                seen = tree.step(reading)
                empty = empty + 1 if seen.running == 0 else 0
                if empty >= 2:
                    return "nothing left"
                if isinstance(holds, Unread):
                    usage.failed(started, holds.reason)
                else:
                    unseen = blind(seen.names, self.hold, holds)
                    usage.read(started, seen.cpu, interval, self.say, unseen)
            # the one twentieth; while nothing is seen, the next reading confirms it at once
            interval = SHARE * cost if empty else max(base, SHARE * cost)
            self.record(usage.use(started), interval)
            next_at = started + interval


def _holds(root: Path, hold: str) -> Holds:
    store = Store(root, "compute.json", ComputeLedger, "compute ledger", "its commands", time.sleep)
    lock = root / LOCKS / f"{hold}.lock"

    def holds() -> Sequence[Hold] | Unread | Ended:
        try:
            ledger = store.read()
        except CapacityError as exc:
            if not lock.exists():
                return "no lock file"
            return Unread(reason=f"the CPU ledger cannot be read: {exc}")
        if all(h.id != hold for h in ledger.holds):
            return "gone"
        if not lock.exists():
            return "no lock file"
        return ledger.holds

    return holds


def _helper(hold: str, argv: Sequence[str]) -> None:
    root_text, pid, granted, name, most, window, ready, err = argv
    out = int(err)
    os.set_inheritable(out, False)  # nothing the helper starts holds the command's stderr
    root = Path(root_text)
    locks = root / LOCKS
    quiet = os.open(os.devnull, os.O_WRONLY)
    try:
        end = EndOf(int(pid))
        why = None if hold_use_lock(locks, hold) is not None else "its helper cannot take its lock"
    except OSError as exc:
        why = f"its helper cannot watch for the command's end: {_why(exc)}"
    if why is not None:
        os.write(int(ready), why.encode())
        return
    ended = threading.Event()

    def let_go() -> None:
        # the write's timer must interrupt the main thread, so this one never takes it
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
        end.wait()
        os.dup2(quiet, out, inheritable=False)
        ended.set()

    threading.Thread(target=let_go, daemon=True).start()
    try:
        os.write(int(ready), READY)
    except OSError:  # fr did not wait for it
        with contextlib.suppress(OSError):
            use_lock(locks, hold).unlink()
        return
    os.close(int(ready))

    def record(use: Use, interval: float) -> None:
        with contextlib.suppress(OSError):
            write_use(locks, hold, use, interval, datetime.now(UTC))

    watch = Watch(
        hold=hold,
        root=int(pid),
        granted=int(granted),
        name=name,
        most=int(most),
        window=int(window),
        own=os.getpid(),
        read=read_tree,
        holds=_holds(root, hold),
        wait=ended.wait,
        sleep=time.sleep,
        clock=time.monotonic,
        say=lambda line: say(line, out, ended),
        record=record,
    )
    try:
        over = watch.run()
    except Exception as exc:  # noqa: BLE001 - its type, as its text may hold anything
        record(Use("unknown", f"{FAILED}: {type(exc).__name__}"), watch.window / READINGS)
        return
    if over == "gone":
        for path in (use_json(locks, hold), use_lock(locks, hold)):
            with contextlib.suppress(OSError):
                path.unlink()


def main(argv: Sequence[str]) -> None:
    """The helper's start: read the reservation's id, fork, and end the first process at once."""
    hold = sys.stdin.read()
    if os.fork():
        os._exit(0)
    try:
        _helper(hold, argv)
    finally:  # a helper that fails leaves the command alone
        os._exit(0)


if __name__ == "__main__":
    main(sys.argv[1:])
