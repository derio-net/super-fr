"""Shared nonblocking OS-backed file ownership with independent exclusion verification.

Some shared filesystems acknowledge flock without excluding another process. Never
yield ownership there: this infrastructure helper probes that contract, not a forge.

A lock file is this user's own private regular file in a directory this user owns
(`open_lock_file`): anything else at its path is `FileLockUnsafe`, refused unchanged.
"""

from __future__ import annotations

import errno
import fcntl
import os
import stat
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


class FileLockUnsafe(FileLockError):  # noqa: N818 - reads as the state it names
    """Something other than this user's own regular file stands at the lock path, or its
    directory is another user's or shared with other users on purpose (sticky, and group or
    other may write in it): refused unchanged, never waited on."""


_OPEN_FLAGS = os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
"""Read and write: NFSv4 grants a shared lock only on a descriptor open for reading, an
exclusive one only on one open for writing. No link is followed and no FIFO is waited on."""
_UNSAFE_ERRNOS = frozenset({errno.ELOOP, errno.ENXIO, errno.EISDIR, errno.EOPNOTSUPP})
"""What an open of a link, a FIFO, a directory or a socket (macOS) at the path can fail with."""
_NO_FILE = "a link, a FIFO, a socket or a directory"
_CREATE_TRIES = 5
"""macOS answers `openat(O_CREAT)` with ENOENT when another process creates the same name in
the same directory at that moment, the directory still there: the next try opens what the
other made. A directory that is really gone fails every try."""


def _refuse_file(path: Path, why: str) -> FileLockUnsafe:
    return FileLockUnsafe(f"{path} is {why}, not a lock file of this user's own; remove it")


def _open_dir(directory: Path) -> int:
    """A descriptor of *directory*, created 0700 when missing, judged before anything is
    created in it: another user's is refused; this user's own loses group and other write,
    unless it is sticky with group or other write (`/tmp` for root), which is shared on
    purpose: refused, its mode left as it is. A link to a directory is judged by what it
    points to; its parents are not judged."""
    created = False
    try:
        directory.mkdir(mode=0o700, parents=True)
        created = True
    except FileExistsError:
        pass
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except NotADirectoryError as exc:
        raise FileLockUnsafe(
            f"the lock directory {directory} is not a directory; use a directory you own"
        ) from exc
    try:
        st = os.fstat(fd)
        if st.st_uid != os.geteuid():
            raise FileLockUnsafe(
                f"the lock directory {directory} is another user's; use a directory you own"
            )
        mode = stat.S_IMODE(st.st_mode)
        if not created and mode & stat.S_ISVTX and mode & 0o022:
            raise FileLockUnsafe(
                f"the lock directory {directory} is shared with other users; "
                "use a directory you own that is not shared"
            )
        want = 0o700 if created else mode & ~0o022  # a new one exact, whatever the umask
        if mode != want:
            os.fchmod(fd, want)
    except BaseException:
        os.close(fd)
        raise
    return fd


def _stands_in(dir_fd: int, name: str) -> bool:
    """Whether something named *name* is in the directory *dir_fd*, a link not followed."""
    try:
        os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except OSError:
        return False
    return True


def open_lock_file(path: Path) -> int:
    """A descriptor of the lock file *path*, open to read and write: this user's own regular file
    with one link, made 0600 (created so when missing). Its directory is judged first
    (`_open_dir`); the file is opened without following a link or waiting, then judged on
    the open descriptor before its mode changes. Anything else is `FileLockUnsafe`; any
    other failure of the open is the `OSError`. The caller closes the descriptor."""
    dir_fd = _open_dir(path.parent)
    try:
        fd = _open_in(dir_fd, path, os.O_CREAT)
    finally:
        os.close(dir_fd)
    return _judged(fd, path)


def open_existing_lock_file(path: Path) -> int:
    """`open_lock_file` without creating anything: a missing file is the `FileNotFoundError`,
    a missing directory too, and a directory that is not this user's own is `FileLockUnsafe`
    unchanged. The checker of another process's lock opens it so, since a lock it created
    would read as free."""
    try:
        dir_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except NotADirectoryError as exc:
        raise FileLockUnsafe(f"the lock directory {path.parent} is not a directory") from exc
    try:
        if os.fstat(dir_fd).st_uid != os.geteuid():
            raise FileLockUnsafe(f"the lock directory {path.parent} is another user's")
        fd = _open_in(dir_fd, path, 0)
    finally:
        os.close(dir_fd)
    return _judged(fd, path, fix_mode=False)


def _open_in(dir_fd: int, path: Path, create: int) -> int:
    """*path*'s name opened in *dir_fd* by the lock file's flags, plus *create*."""
    for attempt in range(_CREATE_TRIES):
        try:
            return os.open(path.name, _OPEN_FLAGS | create, 0o600, dir_fd=dir_fd)
        except FileNotFoundError:
            if not create or attempt == _CREATE_TRIES - 1:
                raise
        except OSError as exc:
            if exc.errno in _UNSAFE_ERRNOS:
                raise _refuse_file(path, _NO_FILE) from exc
            if isinstance(exc, PermissionError) and _stands_in(dir_fd, path.name):
                # another user's private file fails the open before it can be judged
                raise _refuse_file(path, "a file this user cannot open") from exc
            raise
    raise AssertionError("unreachable")  # pragma: no cover


def _judged(fd: int, path: Path, *, fix_mode: bool = True) -> int:
    """*fd* when it is this user's own regular file with one link, made 0600 when *fix_mode*;
    closed and `FileLockUnsafe` otherwise."""
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise _refuse_file(path, "no regular file")
        if st.st_uid != os.geteuid():
            raise _refuse_file(path, "another user's file")
        if st.st_nlink != 1:
            raise _refuse_file(path, f"a file with {st.st_nlink} hard links")
        if fix_mode and stat.S_IMODE(st.st_mode) != 0o600:
            os.fchmod(fd, 0o600)
    except BaseException:
        os.close(fd)
        raise
    return fd


def read_own_file(path: Path) -> bytes:
    """The bytes of *path* when it is this user's own regular file, read without following
    a link or waiting; `FileLockUnsafe` for anything else, the `OSError` of a failed open."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except OSError as exc:
        if exc.errno in _UNSAFE_ERRNOS:
            raise _refuse_file(path, _NO_FILE) from exc
        raise
    try:  # judged before `fdopen`, which raises on a directory and leaves the descriptor open
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid():
            raise _refuse_file(path, "no regular file of this user's own")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            return handle.read()
    finally:
        os.close(fd)


@contextmanager
def exclusive_file_lock(path: Path) -> Iterator[None]:
    fd = open_lock_file(path)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise FileLockHeld("locked") from exc
        try:
            try:
                probe = subprocess.run(
                    [
                        sys.executable,
                        "-P",
                        "-c",
                        "import fcntl,os,sys\n"
                        "flags = os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK\n"
                        "f = os.open(sys.argv[1], flags)\n"
                        "try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
                        "except BlockingIOError: sys.exit(3)\nsys.exit(0)\n",
                        str(path),
                    ],
                    stdin=subprocess.DEVNULL,  # never fr's own, which may be a closed terminal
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
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)
