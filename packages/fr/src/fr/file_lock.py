"""Shared nonblocking OS-backed file ownership with independent exclusion verification.

Some shared filesystems acknowledge flock without excluding another process. Never
yield ownership there: this infrastructure helper probes that contract, not a forge.
"""

from __future__ import annotations

import fcntl
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class FileLockError(Exception):
    """Contention or unverifiable OS exclusion is not permission to mutate."""


class FileLockHeld(FileLockError):  # noqa: N818 - reads as the state it names
    """Another open file description holds the lock: contention, the one retryable case."""


class FileLockUnconfirmed(FileLockError):  # noqa: N818 - reads as the state it names
    """The exclusion probe timed out or could not run: the lock cannot be confirmed, which
    may heal, unlike a filesystem shown not to enforce it."""


@contextmanager
def exclusive_file_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise FileLockHeld("locked") from exc
        try:
            try:
                probe = subprocess.run(
                    [
                        sys.executable,
                        "-P",
                        "-c",
                        "import fcntl,sys\nwith open(sys.argv[1], 'a') as f:\n"
                        " try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
                        " except BlockingIOError: sys.exit(3)\n sys.exit(0)\n",
                        str(path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
            except (subprocess.TimeoutExpired, OSError) as exc:
                raise FileLockUnconfirmed(
                    f"cannot confirm the lock: its probe failed ({exc})"
                ) from exc
            if probe.returncode == 0:
                raise FileLockError("filesystem does not enforce lock")
            if probe.returncode != 3:
                detail = (probe.stderr or "").strip()[-400:] or "no stderr"
                raise FileLockUnconfirmed(
                    f"cannot confirm the lock: its probe exited {probe.returncode} ({detail})"
                )
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
