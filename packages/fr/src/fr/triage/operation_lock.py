"""Nonblocking OS ownership of a scope's replacement writer (scope before pane), and the
state-write lock that serialises the driver's passes and `fr triage state import` on one
state directory (spec 2026-11-30-queue-followups-2 R12, R13, §F).

Both live under one root, `$FR_TRIAGE_LOCK_DIR` (default `~/.cache/fr/triage-locks/`, also
when it is empty), outside every state directory: a directory of the user's own, its lock
files the user's own private regular files (`fr.file_lock.open_lock_file`). Lock order:
`drive.lock` before the state-write lock;
import takes only the state-write lock; `replacement_scope_lock` never nests with it.

The lock is not re-entrant (flock is per open file description, so a second take in the
same process contends with the first). The driver's takes (`driver_state_lock`,
`pass_state_lock`) are: a driver take nested in a driver hold of the same thread takes
nothing, so a lease renewal inside a pass, or a pass's save, never blocks on its own pass.
An import's `state_write_lock` neither reads nor sets that mark.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fr.artifacts.atomic import write_text_atomic
from fr.file_lock import (
    FileLockError,
    FileLockHeld,
    FileLockUnconfirmed,
    FileLockUnsafe,
    exclusive_file_lock,
    read_own_file,
)
from fr.triage.drive_errors import DriverRefusal, TransientPassFailure
from fr.triage.errors import TriageError

PASS_WAIT = 600.0
"""Seconds a driver pass waits for the state-write lock (R13)."""
RETRY = 0.5
"""Seconds between two non-blocking takes of a held lock."""
_clock: Callable[[], float] = time.monotonic
_sleep: Callable[[float], None] = time.sleep
"""The clock and the wait every take reads when given none: a test's one seam."""


LOCK_DIR_HINT = "set FR_TRIAGE_LOCK_DIR to a reliable local directory you own"
"""What a triage lock that cannot be used asks of the operator."""


def lock_root() -> Path:
    """Where every triage lock lives: `$FR_TRIAGE_LOCK_DIR`, or the default when it is unset
    or empty (never the current directory)."""
    from fr.isolation.types import _home

    return Path(os.environ.get("FR_TRIAGE_LOCK_DIR") or _home() / ".cache" / "fr" / "triage-locks")


def _key(target: Path) -> str:
    return hashlib.sha256(str(target.resolve()).encode()).hexdigest()


@contextmanager
def replacement_scope_lock(target: Path) -> Iterator[None]:
    path = lock_root() / f"{_key(target)}.lock"
    stack = ExitStack()
    try:  # only the take is judged: the body's own errors pass through
        stack.enter_context(exclusive_file_lock(path))
    except FileLockHeld as exc:  # another directory would be another lock: never advise one
        raise TriageError(
            f"another fr is replacing a batch in this scope ({path}); run the command again "
            "when it is done"
        ) from exc
    except FileLockUnconfirmed as exc:
        raise TriageError(f"scope replacement lock {path}: {exc}; run the command again") from exc
    except (FileLockError, OSError) as exc:
        raise TriageError(
            f"cannot take the scope replacement lock {path}: {exc}; {LOCK_DIR_HINT}"
        ) from exc
    with stack:
        yield


class StateLockTimeout(TriageError):  # noqa: N818 - the name the spec gives it
    """The state-write lock stayed held for the whole wait."""


class StateLockUnenforced(TriageError):  # noqa: N818 - the name the spec gives it
    """The filesystem under the lock root does not enforce the lock: never wait on it."""


class StateLockUnconfirmed(TriageError):  # noqa: N818 - names the state it reports
    """The lock's exclusion probe timed out or failed: the lock cannot be confirmed now. A
    pass reads it as transient, an import refuses; never a wait, never a traceback."""


def _state_key(target: Path) -> str:
    """The state directory's identity: its device and inode once it exists, so a symlink
    and, on a case-insensitive filesystem, a case-differing spelling are one lock. A
    directory that does not exist yet is keyed on its resolved path: no take creates it (an
    import that refuses must leave nothing behind), and a driver's state directory always
    exists before its first write."""
    resolved = target.resolve()
    try:
        st = resolved.stat()
    except OSError:
        return _key(resolved)
    return hashlib.sha256(f"dev:{st.st_dev}:ino:{st.st_ino}".encode()).hexdigest()


def state_lock_path(target: Path) -> Path:
    """The state-write lock of the state directory *target*, keyed on its identity."""
    return lock_root() / f"{_state_key(target)}.state.lock"


def _note_path(target: Path) -> Path:
    return state_lock_path(target).with_suffix(".holder")


def _alive(pid: object) -> bool:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # it exists, as another user's process
        return True
    except OSError:
        return False
    return True


def state_lock_holder(target: Path) -> dict[str, Any] | None:
    """The holder note of *target*'s state-write lock (`pid`, `what`, `since`), or None:
    also None for a note whose pid is no longer alive, so a dead process is never named, and
    for a note that is not the user's own regular file (a link, another user's)."""
    try:
        note = json.loads(read_own_file(_note_path(target)).decode("utf-8"))
    except OSError, ValueError, FileLockUnsafe:
        return None
    if not isinstance(note, dict) or not _alive(note.get("pid")):
        return None
    return note


def _holder_text(target: Path) -> str:
    note = state_lock_holder(target)
    if note is None:
        return "an unnamed holder"
    return f"pid {note.get('pid')} ({note.get('what')}) since {note.get('since')}"


def _take(
    target: Path,
    *,
    wait: float,
    say: Callable[[str], None],
    what: str,
    clock: Callable[[], float] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> ExitStack:
    """Take the lock (retrying while it is held, up to *wait* seconds) and write the
    holder note; the returned stack removes the note, then releases the lock."""
    clock, sleep = clock or _clock, sleep or _sleep
    path = state_lock_path(target)
    deadline = clock() + wait
    told = False
    while True:
        stack = ExitStack()
        try:
            stack.enter_context(exclusive_file_lock(path))
        except FileLockUnconfirmed as exc:
            raise StateLockUnconfirmed(f"state-write lock {path}: {exc}") from exc
        except FileLockUnsafe as exc:  # never waited on: no holder will ever release it
            raise StateLockUnenforced(
                f"state-write lock in {path.parent}: {exc}; {LOCK_DIR_HINT}"
            ) from exc
        except OSError as exc:  # the lock root or file cannot be made or opened (l-errors-r2)
            raise StateLockUnenforced(
                f"state-write lock {path}: cannot open it ({exc}); {LOCK_DIR_HINT}"
            ) from exc
        except FileLockError as exc:
            if not isinstance(exc, FileLockHeld):
                raise StateLockUnenforced(
                    f"state-write lock {path}: {exc}; use a reliable local FR_TRIAGE_LOCK_DIR"
                ) from exc
            holder = _holder_text(target)
            if clock() >= deadline:
                raise StateLockTimeout(
                    f"the state of {target} is locked by {holder}; waited {wait:g}s"
                ) from exc
            if not told:
                say(f"the state of {target} is locked by {holder}; waiting up to {wait:g}s")
                told = True
            sleep(RETRY)
            continue
        note = _note_path(target)
        since = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            write_text_atomic(note, json.dumps({"pid": os.getpid(), "what": what, "since": since}))
        except OSError as exc:
            stack.close()  # never keep the lock past a take that failed (p4-r6)
            raise StateLockUnconfirmed(
                f"state-write lock {path}: cannot write its holder note {note} ({exc})"
            ) from exc
        except BaseException:
            stack.close()
            raise
        stack.callback(note.unlink, missing_ok=True)  # runs before the lock is released
        return stack


@contextmanager
def state_write_lock(
    target: Path,
    *,
    wait: float,
    say: Callable[[str], None],
    what: str,
    clock: Callable[[], float] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> Iterator[None]:
    """Hold the state-write lock of *target* for the body (R12, R13). A held lock is named
    once through *say*, then retried every 0.5 s for up to *wait* seconds:
    `StateLockTimeout` names the holder. A lock the filesystem does not enforce raises
    `StateLockUnenforced` at once. Only the take is judged: the body's own errors pass."""
    with _take(target, wait=wait, say=say, what=what, clock=clock, sleep=sleep):
        yield


_DRIVER_HOLDS = threading.local()
"""The state keys this thread's driver takes hold: the one re-entrancy mark."""


def _driver_held() -> set[str]:
    held: set[str] | None = getattr(_DRIVER_HOLDS, "keys", None)
    if held is None:
        held = _DRIVER_HOLDS.keys = set()
    return held


def _driver_take(target: Path, *, wait: float, say: Callable[[str], None], what: str) -> ExitStack:
    """A driver take, re-entrant per thread: nested in this thread's own driver hold of the
    same state directory it takes nothing (an empty stack); otherwise `_take`, marked held
    until its stack closes."""
    held = _driver_held()
    key = _state_key(target)
    if key in held:
        return ExitStack()
    stack = _take(target, wait=wait, say=say, what=what)
    held.add(key)
    stack.callback(held.discard, key)  # LIFO: unmarked first, then the note, then the lock
    return stack


@contextmanager
def driver_state_lock(
    target: Path, *, say: Callable[[str], None], what: str, wait: float | None = None
) -> Iterator[None]:
    """One driver write's short hold of the state-write lock (a lease renewal or release,
    `drive record`, a stop's board), waiting up to `PASS_WAIT` seconds like a pass; a no-op
    nested in a driver hold of this thread. It raises the `TriageError`s of `_take`
    (`StateLockTimeout`, `StateLockUnenforced`, `StateLockUnconfirmed`)."""
    with _driver_take(target, wait=PASS_WAIT if wait is None else wait, say=say, what=what):
        yield


def pass_state_lock(
    target: Path, *, yes: bool, say: Callable[[str], None], what: str = "driver pass"
) -> AbstractContextManager[Any]:
    """A driver pass's hold of the state-write lock (R12), taken when called: under --yes
    only, waiting up to `PASS_WAIT` seconds, where a timeout or a lock that cannot be
    confirmed is the transient `state-lock` failure and an unenforced lock a refusal. A plan
    pass (no --yes) writes no state and takes nothing; neither does a take nested in a driver
    hold of this thread."""
    if not yes:
        return ExitStack()
    try:
        return _driver_take(target, wait=PASS_WAIT, say=say, what=what)
    except (StateLockTimeout, StateLockUnconfirmed) as exc:
        raise TransientPassFailure("state-lock", str(exc), original=exc) from exc
    except StateLockUnenforced as exc:
        raise DriverRefusal("state-lock", str(exc)) from exc
