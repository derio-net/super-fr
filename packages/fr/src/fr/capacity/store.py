"""One JSON file of the host ledger under its one verified lock (spec 2026-12-batch-host-capacity
R1, 2026-12-batch-compute-admission R1).

`capacity.json` and `compute.json` are each a `Store` over the same `capacity.lock`, so a
session and a command never change the host's counts at once. A file fr cannot read, that is
not the model, or that a newer fr wrote is an error that grants nothing, and is never replaced.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from fr.artifacts.atomic import write_text_atomic
from fr.capacity.model import CapacityError
from fr.file_lock import FileLockError, FileLockHeld, FileLockUnconfirmed, exclusive_file_lock

LOCK_NAME = "capacity.lock"
LOCK_WAIT = 10.0
LOCK_RETRY = 0.2
MOVE_CACHE = (
    "point FR_HOST_CACHE_DIR at a local directory you own, not shared with other users, for "
    "every fr you run on this host"
)

Lock = Callable[[Path], AbstractContextManager[None]]


class Write(Protocol):
    def __call__(self, path: Path, text: str, *, mode: int) -> Any: ...


class LockBusy(CapacityError):  # noqa: N818 - reads as the state it names
    """Another fr holds the host lock, now or for all of `LOCK_WAIT`."""


class LockUnconfirmed(CapacityError):  # noqa: N818 - reads as the state it names
    """The host lock could not be confirmed now, which may heal."""


class Store[M: BaseModel]:
    """`root/name` holding one *model*, changed only under `root/capacity.lock`. *kind* names
    the file in errors ("capacity ledger"); *users* what must have ended before it is moved
    aside ("its sessions")."""

    def __init__(
        self,
        root: Path,
        name: str,
        model: type[M],
        kind: str,
        users: str,
        sleep: Callable[[float], None],
        lock: Lock = exclusive_file_lock,
        write: Write = write_text_atomic,
    ) -> None:
        self.root = root
        self.file = root / name
        self.lock = root / LOCK_NAME
        self._model = model
        self._kind = kind
        self._aside = (
            f"nothing is reserved until it is repaired, or moved aside once {users} have ended"
        )
        self._sleep = sleep
        self._lock = lock
        self._write = write

    @contextmanager
    def locked(self, *, wait: bool = True) -> Iterator[None]:
        """The host lock, retried for `LOCK_WAIT` seconds, then `LockBusy`; without *wait* at
        once. One that cannot be confirmed is `LockUnconfirmed`, and one that cannot be used
        any other `CapacityError`, at once."""
        tries = round(LOCK_WAIT / LOCK_RETRY) if wait else 0
        with ExitStack() as stack:
            for attempt in range(tries + 1):
                try:
                    stack.enter_context(self._lock(self.lock))
                    break
                except FileLockHeld:
                    if not wait:
                        raise LockBusy(f"the host capacity lock {self.lock} is busy") from None
                    if attempt == tries:
                        raise LockBusy(
                            f"the host capacity ledger is locked by another fr ({self.lock}) "
                            f"for more than {LOCK_WAIT:g} s"
                        ) from None
                    self._sleep(LOCK_RETRY)
                except FileLockUnconfirmed as exc:
                    raise LockUnconfirmed(
                        f"the host capacity lock {self.lock} cannot be confirmed now: {exc}; "
                        "try again"
                    ) from exc
                except FileLockError as exc:
                    raise CapacityError(
                        f"the host capacity lock {self.lock} cannot be used: {exc}; {MOVE_CACHE}"
                    ) from exc
                except OSError as exc:  # its directory or file cannot be made or opened
                    raise CapacityError(
                        f"the host capacity lock {self.lock} cannot be opened: {exc}; {MOVE_CACHE}"
                    ) from exc
            yield

    def read(self) -> M:
        """The file's model; an absent file is an empty one."""
        try:
            text = self.file.read_text(encoding="utf-8")
        except FileNotFoundError:
            return self._model()
        except (OSError, UnicodeDecodeError) as exc:
            raise CapacityError(f"{self.file} cannot be read: {exc}; {self._aside}") from exc
        try:
            raw = json.loads(text)
        except ValueError as exc:
            raise CapacityError(f"{self.file} is not JSON ({exc}); {self._aside}") from exc
        version = raw.get("version") if isinstance(raw, dict) else None
        newest = self._model.model_fields["version"].default
        if isinstance(version, int) and version > newest:
            raise CapacityError(
                f"{self.file} was written by a newer fr (version {version}); upgrade fr"
            )
        missing = [k for k in self._model.model_fields if isinstance(raw, dict) and k not in raw]
        if missing:  # fr writes every key: without one, something may be uncounted
            raise CapacityError(f"{self.file} has no `{missing[0]}`; {self._aside}")
        try:
            return self._model.model_validate(raw)
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(p) for p in first["loc"]) or "the document"
            raise CapacityError(
                f"{self.file} is not a {self._kind} ({where}: {first['msg']}); {self._aside}"
            ) from exc

    def write(self, value: M) -> None:
        """Replace the file at once, private to this user."""
        try:
            self._write(self.file, value.model_dump_json(indent=2) + "\n", mode=0o600)
        except OSError as exc:
            raise CapacityError(f"{self.file} cannot be written: {exc}") from exc
