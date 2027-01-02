"""The helper that measures one command started with `fr hosts run` (spec
2027-01-batch-custom-compute-budget R5, R9-R11, R13).

`start` runs in fr just before it becomes the command. It starts a fresh Python with this
module, whose first process forks and ends at once, and which fr collects, so the command never
has a child it did not start. The helper then registers for the end of fr's pid (`pidfd_open` on
Linux, by the system call itself where Python lacks it; `kqueue` on macOS), takes its own lock,
and only then writes one byte to a pipe: fr is still that pid while it waits, so the helper
never watches a stranger. fr waits at most 5 s.

    fr hosts run                         helper
      start ---------------------------> fork, the parent ends; register for the end of <pid>
      <--------------- ready -----------
      exec the command                    base line, then a reading every 10 s
                                          one line on stderr when use goes over, one when back
      ends ---------------------------->  let go of stderr; end when nothing of the hold is left

The helper holds nothing of fr's but a copy of its stderr: not the reservation's lock, not its
id. Its own stderr is `/dev/null`, so nothing Python prints reaches the command's, and nothing it
starts inherits that copy. It never changes the flags of stderr, writes at most 512 bytes in one
write when `poll` says there is room, under a timer, and drops a line it cannot write within a
second. A second thread only waits for the end of the pid and then points the copy at
`/dev/null`, whatever the readings do; a write under way then ends by its timer. It reads
`compute.json` without the ledger's lock and frees nothing.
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

from fr.capacity.alive import lock_state
from fr.capacity.cpu_time import Tree as Processes
from fr.capacity.cpu_time import read_tree
from fr.capacity.host_compute import LOCKS
from fr.capacity.model import CapacityError, ComputeLedger, Hold, Unread
from fr.capacity.store import Store
from fr.capacity.use import READINGS, SHARE, Tree, Usage, Use, blind, safe_name
from fr.capacity.use_file import hold_use_lock, use_json, use_lock, write_use

READY = b"\x01"
READY_WAIT = 5.0
WRITE_WAIT = 1.0

Ended = Literal["gone", "no lock file", "nothing left"]
Holds = Callable[[], Sequence[Hold] | Unread | Ended]
"""The holds of the ledger, or why the helper ends: the reservation is gone, or its lock file
is missing."""


# -- fr's side ----------------------------------------------------------------------------------


def measured(root: Path, chain: Sequence[str]) -> bool:
    """Whether a reservation in *chain* has a live helper, which measures this one too."""
    return any(lock_state(use_lock(root / LOCKS, i)) == "held" for i in chain)


def start(root: Path, hold: str, granted: int, name: str, most: int, window: int) -> bool:
    """Start the helper of *hold* for this process, which is about to become its command, and
    wait for it to be ready, at most 5 s; whether it is. *root* is the ledger's directory."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("FR_COMPUTE_")}
    shown = safe_name(name).replace("=", "?")
    deadline = time.monotonic() + READY_WAIT
    try:
        read, write = os.pipe()
    except OSError:
        return False
    try:
        try:
            err = os.dup(2)
        except OSError:
            os.close(write)
            return False
        argv = [str(a) for a in (hold, root, os.getpid(), granted, shown, most, window)]
        try:
            child = subprocess.Popen(
                [sys.executable, "-P", "-m", "fr.capacity.watch", *argv, str(write), str(err)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                pass_fds=(write, err),
                start_new_session=True,
                env=env,
            )
        finally:
            os.close(write)
            os.close(err)
        try:
            child.wait(READY_WAIT)  # it forks and ends at once
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            return False
        ready, _, _ = select.select([read], [], [], max(0.0, deadline - time.monotonic()))
        return bool(ready) and os.read(read, 1) == READY
    except OSError:
        return False
    finally:
        os.close(read)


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
    cannot be registered, or the process is gone already. One thread waits on it."""

    def __init__(self, pid: int) -> None:
        self._ended = False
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

    def wait(self, timeout: float | None) -> bool:
        """Whether the process ended, waiting for it at most *timeout* seconds (None: until it
        does)."""
        if not self._ended:
            if self._kq is not None:
                self._ended = bool(self._kq.control(None, 1, timeout))
            else:
                self._ended = bool(select.select([self._fd], [], [], timeout)[0])
        return self._ended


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
    read: Callable[[], Processes | Unread]
    holds: Holds
    wait: Callable[[float], bool]
    """Waits at most that long for the command's end; whether it ended."""
    sleep: Callable[[float], None]
    clock: Callable[[], float]
    say: Callable[[str], bool]
    """Writes a line to the command's stderr; whether it did."""
    record: Callable[[Use, float], None]
    """Writes the use, with the interval of the readings."""

    def run(self) -> Ended:
        tree = Tree(self.hold, self.root, self.own)
        now = self.clock()
        usage = Usage(
            self.hold, self.name, self.granted, most=self.most, window=self.window, now=now
        )
        base = self.window / READINGS
        interval, next_at, empty, ended = base, now, 0, False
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
                usage.failed(started, reading.reason)
            else:
                seen = tree.step(reading)
                empty = empty + 1 if seen.members == 0 else 0
                if empty >= 2:
                    return "nothing left"
                if isinstance(holds, Unread):
                    usage.failed(started, holds.reason)
                else:
                    unseen = blind(seen.names, self.hold, holds)
                    usage.read(started, seen.cpu, interval, self.say if not ended else _no, unseen)
            # the one twentieth; while nothing is seen, the next reading confirms it at once
            interval = SHARE * cost if empty else max(base, SHARE * cost)
            self.record(usage.use(started), interval)
            next_at = started + interval


def _no(_line: str) -> bool:
    """A line after the command's end is never written."""
    return False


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


def _helper(argv: Sequence[str]) -> None:
    hold, root_text, pid, granted, name, most, window, ready, err = argv
    out = int(err)
    os.set_inheritable(out, False)  # nothing the helper starts holds the command's stderr
    root = Path(root_text)
    locks = root / LOCKS
    quiet = os.open(os.devnull, os.O_WRONLY)
    end = EndOf(int(pid))
    lock = hold_use_lock(locks, hold)
    if lock is None:
        return
    ended = threading.Event()

    def let_go() -> None:
        # the write's timer must interrupt the main thread, so this one never takes it
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
        end.wait(None)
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
            write_use(locks, hold, use, int(window), interval, datetime.now(UTC))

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
    if watch.run() == "gone":
        for path in (use_json(locks, hold), use_lock(locks, hold)):
            with contextlib.suppress(OSError):
                path.unlink()


def main(argv: Sequence[str]) -> None:
    """The helper's start: fork, and end the first process at once."""
    if os.fork():
        os._exit(0)
    try:
        _helper(argv)
    except BaseException:  # noqa: BLE001, S110 - a helper that fails leaves the command alone
        pass
    os._exit(0)


if __name__ == "__main__":
    main(sys.argv[1:])
