"""Nonblocking OS ownership of a scope's replacement writer (scope before pane), and the
state-write lock that serialises the driver's passes and `fr triage state import` on one
state directory (spec 2026-11-30-queue-followups-2 R12, R13, §F).

Both live under one root, `$FR_TRIAGE_LOCK_DIR` (default `~/.cache/fr/triage-locks/`),
outside every state directory. Lock order: `drive.lock` before the state-write lock;
import takes only the state-write lock; `replacement_scope_lock` never nests with it.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fr.file_lock import FileLockError, exclusive_file_lock
from fr.triage.drive_errors import DriverRefusal, TransientPassFailure
from fr.triage.errors import TriageError

PASS_WAIT = 600.0
"""Seconds a driver pass waits for the state-write lock (R13)."""
RETRY = 0.5
"""Seconds between two non-blocking takes of a held lock."""
_clock: Callable[[], float] = time.monotonic
_sleep: Callable[[float], None] = time.sleep
"""The clock and the wait every take reads when given none: a test's one seam."""


def _lock_root() -> Path:
    return Path(os.environ.get("FR_TRIAGE_LOCK_DIR", Path.home() / ".cache/fr/triage-locks"))


def _key(target: Path) -> str:
    return hashlib.sha256(str(target.resolve()).encode()).hexdigest()


@contextmanager
def replacement_scope_lock(target: Path) -> Iterator[None]:
    path = _lock_root() / f"{_key(target)}.lock"
    try:
        with exclusive_file_lock(path):
            yield
    except FileLockError as exc:
        raise TriageError(
            f"scope replacement writer: {exc}; use reliable local FR_TRIAGE_LOCK_DIR"
        ) from exc


class StateLockTimeout(TriageError):  # noqa: N818 - the name the spec gives it
    """The state-write lock stayed held for the whole wait."""


class StateLockUnenforced(TriageError):  # noqa: N818 - the name the spec gives it
    """The filesystem under the lock root does not enforce the lock: never wait on it."""


def state_lock_path(target: Path) -> Path:
    """The state-write lock of the state directory *target*, keyed on its resolved path."""
    return _lock_root() / f"{_key(target)}.state.lock"


def _note_path(target: Path) -> Path:
    return state_lock_path(target).with_suffix(".holder")


def state_lock_holder(target: Path) -> dict[str, Any] | None:
    """The holder note of *target*'s state-write lock (`pid`, `what`, `since`), or None."""
    try:
        note = json.loads(_note_path(target).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return note if isinstance(note, dict) else None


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
        except FileLockError as exc:
            if str(exc) != "locked":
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
        note.write_text(
            json.dumps({"pid": os.getpid(), "what": what, "since": since}), encoding="utf-8"
        )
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


def pass_state_lock(
    target: Path, *, yes: bool, say: Callable[[str], None]
) -> AbstractContextManager[Any]:
    """A driver pass's hold of the state-write lock (R12), taken when called: under --yes
    only, waiting up to `PASS_WAIT` seconds, where a timeout is the transient `state-lock`
    failure and an unenforced lock a refusal. A plan pass (no --yes) writes no state and
    takes nothing."""
    if not yes:
        return ExitStack()
    try:
        return _take(target, wait=PASS_WAIT, say=say, what="driver pass")
    except StateLockTimeout as exc:
        raise TransientPassFailure("state-lock", str(exc), original=exc) from exc
    except StateLockUnenforced as exc:
        raise DriverRefusal("state-lock", str(exc)) from exc
