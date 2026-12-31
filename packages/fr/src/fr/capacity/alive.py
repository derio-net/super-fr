"""Is anything of a CPU reservation left (spec 2026-12-batch-compute-admission R9, R10).

A hold ends only when no process holds the lock file its command inherited, no process of the
user is seen to carry its id in the environment it was started with, twice in a row, and no
hold nested in it is left. A process id is never stored as proof, so a reused one frees
nothing. What fr cannot tell is `unknown` with the reason, and the hold stays. A checker opens
a lock file without creating it: a missing one is unknown, never free.
"""

from __future__ import annotations

import fcntl
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fr.capacity.host import SampleFailed
from fr.capacity.model import Hold, Unread
from fr.file_lock import FileLockUnsafe, open_existing_lock_file

HOLD_VARIABLE = "FR_COMPUTE_HOLD"
PS = ("ps", "-Eww", "-axo", "pid=,command=")
PS_TIMEOUT = 10.0
_CARRIED = re.compile(rf"(?:^|\s){HOLD_VARIABLE}=(\S*)")

LockState = Literal["held", "free"] | Unread
Processes = Mapping[int, tuple[str, ...]]
"""The user's processes that carry `FR_COMPUTE_HOLD`, by pid: the ids of its chain."""
RunPs = Callable[[Sequence[str], Mapping[str, str], float], str]
"""Runs a command with an environment and a timeout; its stdout, or `SampleFailed`."""


@dataclass(frozen=True)
class Alive:
    """What is left of one hold: `running` with the processes fr can name, `ended`, or
    `unknown`, each with the reason."""

    state: Literal["running", "ended", "unknown"]
    reason: str
    pids: tuple[int, ...] = ()


def lock_state(path: Path) -> LockState:
    """Whether a process holds the lock file at *path*, opened without creating it."""
    try:
        fd = open_existing_lock_file(path)
    except FileNotFoundError:
        return Unread(reason=f"its lock file {path} is missing")
    except FileLockUnsafe as exc:
        return Unread(reason=str(exc))
    except OSError as exc:
        return Unread(reason=f"its lock file {path} cannot be opened: {exc}")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return "held"
    except OSError as exc:
        return Unread(reason=f"its lock file {path} cannot be locked: {exc}")
    finally:
        os.close(fd)  # drops the lock, if it was taken
    return "free"


def _ids(chain: str) -> tuple[str, ...]:
    return tuple(i for i in chain.split(",") if i)


def parse_ps(text: str) -> Processes | Unread:
    """The carriers in `ps -Eww -axo pid=,command=` output."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return Unread(reason="ps printed nothing")
    found: dict[int, tuple[str, ...]] = {}
    for line in lines:
        pid, _, rest = line.strip().partition(" ")
        carried = _CARRIED.findall(rest)
        if pid.isdigit() and carried:
            found[int(pid)] = tuple(i for chain in carried for i in _ids(chain))
    return found


def _without_variables() -> dict[str, str]:
    """This environment without fr's own variables, so the reader never finds itself."""
    return {k: v for k, v in os.environ.items() if not k.startswith("FR_COMPUTE_")} | {
        "LC_ALL": "C"
    }


def run_ps(argv: Sequence[str], env: Mapping[str, str], timeout: float) -> str:
    try:
        done = subprocess.run(
            list(argv),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
            env=dict(env),
        )
    except FileNotFoundError as exc:
        raise SampleFailed(f"{argv[0]} is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise SampleFailed(f"`{' '.join(argv)}` did not answer within {timeout:g} s") from exc
    except OSError as exc:
        raise SampleFailed(f"{argv[0]} could not run: {exc}") from exc
    if done.returncode != 0:
        said = (done.stderr or "").strip().splitlines()
        raise SampleFailed(
            f"`{' '.join(argv)}` exited {done.returncode}: {said[-1] if said else 'no stderr'}"
        )
    return done.stdout


def read_linux(proc: Path = Path("/proc")) -> Processes | Unread:
    """The carriers among the user's processes in `/proc`. A process whose environment cannot
    be read is passed over."""
    try:
        names = os.listdir(proc)
    except OSError as exc:
        return Unread(reason=f"{proc} cannot be listed: {exc}")
    uid, read, found = os.geteuid(), 0, {}
    for name in names:
        if not name.isdigit():
            continue
        try:
            if os.stat(proc / name).st_uid != uid:
                continue
            data = (proc / name / "environ").read_bytes()
        except OSError:
            continue
        read += 1
        prefix = f"{HOLD_VARIABLE}=".encode()
        for entry in data.split(b"\0"):
            if entry.startswith(prefix):
                found[int(name)] = _ids(entry[len(prefix) :].decode("utf-8", "replace"))
    if not read:
        return Unread(reason=f"no process environment in {proc} could be read")
    return found


def read_processes(platform: str = sys.platform, run: RunPs = run_ps) -> Processes | Unread:
    """One reading of the user's processes that carry an id, now."""
    if platform.startswith("linux"):
        return read_linux()
    if platform == "darwin":
        try:
            return parse_ps(run(PS, _without_variables(), PS_TIMEOUT))
        except SampleFailed as exc:
            return Unread(reason=str(exc))
    return Unread(reason=f"processes cannot be read on {platform}")


def judge(
    hold: Hold,
    lock: LockState,
    readings: Sequence[Processes | Unread],
    nested: Sequence[str],
) -> Alive:
    """What is left of *hold*, from its lock, the readings taken while the lock was free, and
    the ids of the holds nested in it."""
    pids = tuple(
        sorted(
            {
                pid
                for reading in readings
                if not isinstance(reading, Unread)
                for pid, ids in reading.items()
                if hold.id in ids
            }
        )
    )
    if lock == "held":
        return Alive("running", "a process holds its lock", pids)
    if pids:
        return Alive("running", "a process carries its id", pids)
    if nested:
        return Alive("running", f"nested reservations remain: {', '.join(nested)}")
    unread = [r.reason for r in readings if isinstance(r, Unread)]
    if isinstance(lock, Unread):
        return Alive("unknown", lock.reason)
    if unread or len(readings) < 2:
        why = unread[0] if unread else "its processes were not read twice"
        return Alive("unknown", f"its lock is free and its processes cannot be read: {why}")
    if hold.container:
        return Alive(
            "unknown",
            "its lock is free, but fr was ended before its container command returned: the "
            "container may still run",
        )
    return Alive("ended", "its lock is free and no process carries its id")
