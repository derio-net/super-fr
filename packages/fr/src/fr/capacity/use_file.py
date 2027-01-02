"""The measures of a reservation, `compute/<id>.use.json` beside its lock file (spec
2027-01-batch-custom-compute-budget R9, R12, R13).

Only the reservation's helper writes it, whole each time and private to the user, while it
holds `compute/<id>.use.lock`; so a helper that was killed reads as `unknown` at once. The file
records the interval of the readings, and one older than six of them is `unknown` too, as is a
helper that wrote none for six of the usual ones. A file fr cannot read, or one a newer fr
wrote, is `unknown`. `compute.json` does not change.
"""

from __future__ import annotations

import fcntl
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fr.artifacts.atomic import write_text_atomic
from fr.capacity.alive import lock_state
from fr.capacity.model import Unread, Utc
from fr.capacity.use import GAP, READINGS, WINDOW, State, Use, duration
from fr.file_lock import FileLockError, open_lock_file

USE_VERSION: Literal[1] = 1
_TRIES = 5
GONE = "the helper that measured it is gone"
FAILED = "the helper that measured it failed"
"""How the last reason of a helper that failed starts; any other of a helper that is gone is
old."""


class UseRecord(BaseModel):
    """`compute/<id>.use.json`: the state, the CPUs used over *seconds*, since when it is over,
    the interval of the readings, and when it was written."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: Literal[1] = USE_VERSION
    state: State
    reason: str
    used: float | None = Field(ge=0)
    seconds: float = Field(ge=0)
    over_since: Utc | None
    ending: bool = False
    interval: float = Field(gt=0)
    written_at: Utc


def use_json(locks: Path, hold: str) -> Path:
    return locks / f"{hold}.use.json"


def use_lock(locks: Path, hold: str) -> Path:
    return locks / f"{hold}.use.lock"


def hold_use_lock(locks: Path, hold: str) -> int | None:
    """The helper's own lock of *hold*, taken as S4-G takes its lock files; None when another
    holds it or it cannot be made. An older fr removes an unknown `*.lock` that nobody holds,
    so one removed between the open and the lock is made again."""
    path = use_lock(locks, hold)
    for _ in range(_TRIES):
        try:
            fd = open_lock_file(path)
        except FileLockError, OSError:
            return None
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return None
        try:
            if os.stat(path).st_ino == os.fstat(fd).st_ino:
                return fd
        except OSError:
            pass
        os.close(fd)
    return None


def write_use(locks: Path, hold: str, use: Use, interval: float, now: datetime) -> None:
    """Replace the file of *hold* at once, private to this user."""
    record = UseRecord(
        state=use.state,
        reason=use.reason,
        used=use.used,
        seconds=use.seconds,
        over_since=None if use.over_for is None else now - timedelta(seconds=use.over_for),
        ending=use.ending,
        interval=interval,
        written_at=now,
    )
    write_text_atomic(use_json(locks, hold), record.model_dump_json() + "\n", mode=0o600)


def _record(path: Path) -> UseRecord | Unread:
    """What the file at *path* holds; `FileNotFoundError` without one."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise
    except (OSError, ValueError) as exc:
        return Unread(reason=f"{path} cannot be read: {exc}")
    version = raw.get("version") if isinstance(raw, dict) else None
    if isinstance(version, int) and version > USE_VERSION:
        return Unread(reason=f"{path} was written by a newer fr (version {version})")
    try:
        return UseRecord.model_validate(raw)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "the document"
        return Unread(reason=f"{path} cannot be read ({where}: {first['msg']})")


def _stale(path: Path, age: float) -> Use:
    return Use("unknown", f"no reading was recorded for {duration(age)} in {path}")


def read_use(locks: Path, hold: str, now: datetime) -> Use | None:
    """What the helper of *hold* measured, as of *now*; None when nothing measures it."""
    path, lock = use_json(locks, hold), use_lock(locks, hold)
    held = lock_state(lock) == "held"
    try:
        record = _record(path)
    except FileNotFoundError:
        if not held:
            return None
        try:
            age = now.timestamp() - lock.stat().st_mtime  # the helper made it as it started
        except FileNotFoundError:  # it ended meanwhile
            return None
        return _stale(path, age) if age > GAP * WINDOW / READINGS else Use("measuring")
    if not held:
        failed = isinstance(record, UseRecord) and record.reason.startswith(FAILED)
        return Use("unknown", record.reason if failed else GONE)
    if isinstance(record, Unread):
        return Use("unknown", record.reason)
    age = (now - record.written_at).total_seconds()
    if age > GAP * record.interval:
        return _stale(path, age)
    return Use(
        record.state,
        record.reason,
        record.used,
        record.seconds,
        None if record.over_since is None else (now - record.over_since).total_seconds(),
        ending=record.ending,
    )
