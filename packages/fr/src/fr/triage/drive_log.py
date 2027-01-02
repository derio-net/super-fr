"""`drive.log`: what a looping driver and its supervisor print, kept (spec
2026-11-19-batch-train-truth R22-R23).

One host-local file in the scope's state directory, never on the state ref and never read to
decide anything: it is for the operator (`fr triage drive log`, the board's Activity panel).
Each line is `<ISO UTC> <kind> <line>`; a write that would pass the size limit first moves the
file to `drive.log.1`, replacing the previous one, so two files at most remain.
"""

from __future__ import annotations

import fcntl
import os
import re
import time
import traceback
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

LOG_FILE = "drive.log"
LOCK_FILE = "drive.log.lock"
TRACEBACK_FILE = "drive-tracebacks.log"
"""The tracebacks of a looping driver's unexpected failures, one per cause per process
(host-local like `drive.log`, which keeps one line per entry and so cannot hold them)."""
KINDS = ("pass", "action", "transient", "refusal", "restart", "stop", "wait")
LIMIT_BYTES = 5 * 1024 * 1024
FOLLOW_POLL_S = 1.0


class DriveLog:
    """The activity log of the scope whose state directory is *state_dir*."""

    def __init__(self, state_dir: Path, *, limit: int = LIMIT_BYTES) -> None:
        self.path = state_dir / LOG_FILE
        self.previous = state_dir / f"{LOG_FILE}.1"
        self.lock = state_dir / LOCK_FILE
        self.limit = limit

    @contextmanager
    def _locked(self, *, shared: bool = False) -> Iterator[None]:
        """`flock` on a sidecar file: the size check, the rotation and the write of one
        appender are one step across processes, and a reader never sees a half-rotation."""
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        with self.lock.open("ab") as handle:
            fcntl.flock(handle, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def append(self, kind: str, line: str, now: datetime) -> None:
        """Add one entry, rotating first when it would pass the limit. Opened, written and
        closed per line, so a crash loses no earlier line. A multi-line *line* is one entry.
        The size is read again under the lock, so two processes never rotate twice."""
        stamp = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        text = f"{stamp} {kind} {' '.join(line.split())}\n"
        data = text.encode("utf-8")
        with self._locked():
            try:
                size = self.path.stat().st_size
            except FileNotFoundError:
                size = 0
            if size and size + len(data) > self.limit:
                os.replace(self.path, self.previous)
            with self.path.open("ab") as handle:
                handle.write(data)

    @staticmethod
    def _lines(path: Path) -> list[str]:
        try:
            return path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []

    def tail(self, n: int = 50) -> list[str]:
        """The newest *n* lines, oldest first, across the rotation boundary."""
        if n <= 0:
            return []
        with self._locked(shared=True):
            lines = self._lines(self.previous) + self._lines(self.path)
        return lines[-n:]

    def follow(
        self,
        *,
        tail: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
        poll: float = FOLLOW_POLL_S,
    ) -> Iterator[str]:
        """Lines appended from now on, polling every *poll* seconds; with *tail*, the newest
        that many first, from the SAME read that fixes where following starts, so no line
        falls between the two. A rotation (the path now names another file, or a smaller
        one) is followed: the old file's tail is drained, then the new one is read from its
        start. Only whole lines are yielded. Never ends by itself."""
        handle: BinaryIO | None = None
        inode = 0
        pending = b""  # the bytes after the last newline read: a line still being written
        first = True  # the first open starts at the end; any later one (a rotation) at 0
        try:
            if tail is not None:
                with self._locked(shared=True):
                    earlier = self._lines(self.previous)
                    try:
                        handle = self.path.open("rb")
                    except FileNotFoundError:
                        handle = None
                    if handle is not None:
                        inode = os.fstat(handle.fileno()).st_ino
                        lines, pending = self._split(handle.read(), b"")
                    else:
                        lines = []
                first = False
                if tail > 0:
                    yield from (earlier + lines)[-tail:]
            while True:
                try:
                    st: os.stat_result | None = self.path.stat()
                except FileNotFoundError:
                    st = None
                if handle is not None and (
                    st is None or st.st_ino != inode or st.st_size < handle.tell()
                ):
                    lines, pending = self._split(handle.read(), pending)
                    yield from lines
                    if pending:
                        yield pending.decode("utf-8", errors="replace")
                        pending = b""
                    handle.close()
                    handle = None
                if handle is None and st is not None:
                    handle = self.path.open("rb")
                    inode = os.fstat(handle.fileno()).st_ino
                    if first:
                        handle.seek(0, os.SEEK_END)
                    first = False
                if handle is None:
                    first = False  # no file yet: whatever appears is new
                else:
                    lines, pending = self._split(handle.read(), pending)
                    yield from lines
                sleep(poll)
        finally:
            if handle is not None:
                handle.close()

    @staticmethod
    def _split(chunk: bytes, pending: bytes) -> tuple[list[str], bytes]:
        """The whole lines of *pending* + *chunk*, and the unfinished rest."""
        data = pending + chunk
        *whole, rest = data.split(b"\n")
        return [raw.decode("utf-8", errors="replace") for raw in whole], rest


ROUTINE: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("collect", "action", re.compile(r"collect: \d+ issues? viewed, \d+ carried over")),
    ("quiet pass", "pass", re.compile(r"quiet: \d+ probes? unchanged(; in flight .*)?")),
    ("claim refresh", "action", re.compile(r"refresh \S+( \([^)]*\))?: refreshed")),
    ("adopt", "action", re.compile(r"adopt \S+: archived on the default branch already")),
)
"""The closed table of routine lines (spec 2027-01-batch-wave-operations R15): a name, the
entry's kind and the whole of the line the driver writes when the verb succeeds. A queue line
(`wave_queue.queue_line`) that repeats the one before it for its repo is routine too
(`digest`); every other line, a failure or another form of the same verb, is shown whole."""

_QUEUE_LINE = re.compile(r"queue (\S+/\S+): on .*")

SHOWN = 400
"""The newest lines the Operations page folds and shows."""

TERMINAL_LINES = "its last lines:"
"""What a runner's error says right before it quotes a terminal's screen (herdr-core's
`hc_session`, whose errors a test reads through this)."""
TERMINAL_WITHHELD = f"its last lines are in {LOG_FILE} on this host"


def without_terminal(entry: str) -> str:
    """*entry* up to where it quotes a session's terminal, then where those lines are: no page
    shows them (spec 2027-01-batch-wave-operations R19, over R15's whole lines)."""
    said, quoted, _ = entry.partition(TERMINAL_LINES)
    return said + TERMINAL_WITHHELD if quoted else entry


@dataclass(frozen=True)
class Digested:
    """One line of the folded log: a whole entry (*count* 1, no times), or the *count* lines of
    one routine kind with the times of the first and the last."""

    line: str
    count: int = 1
    first: str = ""
    last: str = ""

    @property
    def folded(self) -> bool:
        return bool(self.first)

    @property
    def words(self) -> str:
        if not self.folded:
            return self.line
        lines = "line" if self.count == 1 else "lines"
        return f"{self.line}: {self.count} {lines}, {self.first} to {self.last}"


def _routine(entries: Sequence[str]) -> list[str | None]:
    """Per entry, the name of its routine kind, or None for a line shown whole."""
    out: list[str | None] = []
    before: dict[str, str] = {}
    for entry in entries:
        parts = entry.split(" ", 2)
        kind, text = (parts[1], parts[2]) if len(parts) == 3 else ("", entry)
        name = next((n for n, k, form in ROUTINE if k == kind and form.fullmatch(text)), None)
        queue = _QUEUE_LINE.fullmatch(text) if kind == "action" else None
        if name is None and queue is not None:
            repo = queue.group(1)
            if before.get(repo) == text:
                name = f"queue {repo}, the same line again"
            before[repo] = text
        out.append(name)
    return out


def digest(entries: Sequence[str]) -> list[Digested]:
    """*entries* (oldest first, as `DriveLog.tail` gives them) newest first, the lines of each
    routine kind (`ROUTINE`, a repeated queue line) folded into one at the place of its newest,
    with their number and the time of the first and the last, also when other lines are
    between. Every other line is whole, however many there are (R15), but for a terminal's own
    text (`without_terminal`, R19)."""
    names = _routine(entries)
    folds: dict[str, list[str]] = {}
    for entry, name in zip(entries, names, strict=True):
        if name is not None:
            folds.setdefault(name, []).append(entry.split(" ", 1)[0])
    out: list[Digested] = []
    for entry, name in zip(reversed(entries), reversed(names), strict=True):
        if name is None:
            out.append(Digested(without_terminal(entry)))
        elif name in folds:
            times = folds.pop(name)
            out.append(Digested(name, len(times), times[0], times[-1]))
    return out


def append_traceback(state_dir: Path, cause: str, exc: BaseException, now: datetime) -> Path:
    """Append *exc*'s formatted traceback under a `<ISO UTC> <cause>` heading to
    `TRACEBACK_FILE` in *state_dir*; past the size limit the file is moved to `.1` first, as
    `drive.log` is. The path written."""
    path = state_dir / TRACEBACK_FILE
    stamp = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = f"{stamp} {cause}\n{''.join(traceback.format_exception(exc))}\n"
    state_dir.mkdir(parents=True, exist_ok=True)
    try:
        if path.stat().st_size > LIMIT_BYTES:
            os.replace(path, state_dir / f"{TRACEBACK_FILE}.1")
    except FileNotFoundError:
        pass
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)
    return path
