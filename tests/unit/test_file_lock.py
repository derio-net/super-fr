"""Shared OS-lock infrastructure fails closed on unenforced filesystems."""

import errno
import subprocess

import pytest
from fr import file_lock


def test_exclusive_file_lock_refuses_nested_owner_and_releases(native_herdr_cache):
    path = native_herdr_cache / "shared.lock"
    with file_lock.exclusive_file_lock(path):
        with pytest.raises(file_lock.FileLockError, match="locked"):
            with file_lock.exclusive_file_lock(path):
                pytest.fail("loser admitted")
    with file_lock.exclusive_file_lock(path):
        pass


def test_acknowledged_but_unenforced_lock_never_yields(native_herdr_cache, monkeypatch):
    monkeypatch.setattr(
        file_lock.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args, 0)
    )
    with pytest.raises(file_lock.FileLockError, match="does not enforce"):
        with file_lock.exclusive_file_lock(native_herdr_cache / "shared.lock"):
            pytest.fail("unverified ownership yielded")


def test_the_lock_probe_never_imports_from_the_cwd(native_herdr_cache, tmp_path, monkeypatch):
    """R5: the probe runs `python -P`, so a planted fcntl.py in the cwd is never imported."""
    planted = tmp_path / "cwd"
    planted.mkdir()
    marker = tmp_path / "marker"
    (planted / "fcntl.py").write_text(f"open({str(marker)!r}, 'w').write('x')\n")
    monkeypatch.chdir(planted)
    with file_lock.exclusive_file_lock(native_herdr_cache / "shared.lock"):
        pass
    assert not marker.exists()


def test_contention_is_the_typed_file_lock_held(native_herdr_cache):
    """p4-r4: a held lock raises `FileLockHeld`, a `FileLockError`, so callers judge it by
    type, never by its text."""
    path = native_herdr_cache / "shared.lock"
    with file_lock.exclusive_file_lock(path):
        with pytest.raises(file_lock.FileLockHeld, match="locked"):
            with file_lock.exclusive_file_lock(path):
                pytest.fail("loser admitted")
    assert issubclass(file_lock.FileLockHeld, file_lock.FileLockError)


def test_an_unenforced_lock_is_no_file_lock_held(native_herdr_cache, monkeypatch):
    monkeypatch.setattr(
        file_lock.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args, 0)
    )
    with pytest.raises(file_lock.FileLockError) as raised:
        with file_lock.exclusive_file_lock(native_herdr_cache / "shared.lock"):
            pytest.fail("unverified ownership yielded")
    assert not isinstance(raised.value, file_lock.FileLockHeld)


@pytest.mark.parametrize(
    "error",
    [subprocess.TimeoutExpired(["python"], 5), OSError("no interpreter")],
    ids=["timeout", "oserror"],
)
def test_a_probe_that_fails_is_an_unconfirmed_lock_and_releases(
    native_herdr_cache, monkeypatch, error
):
    """p4-r5: a probe that times out or cannot run leaves the lock unconfirmed: the typed
    `FileLockUnconfirmed`, never the raw error, and the lock is released."""

    def broken(*args, **kwargs):
        raise error

    path = native_herdr_cache / "shared.lock"
    monkeypatch.setattr(file_lock.subprocess, "run", broken)
    with pytest.raises(file_lock.FileLockUnconfirmed, match="cannot confirm"):
        with file_lock.exclusive_file_lock(path):
            pytest.fail("unconfirmed ownership yielded")
    monkeypatch.undo()
    with file_lock.exclusive_file_lock(path):  # released
        pass


@pytest.mark.parametrize("code", [1, -9], ids=["crashed", "killed"])
def test_a_probe_exit_other_than_0_or_3_is_unconfirmed_never_unenforced(
    native_herdr_cache, monkeypatch, code
):
    """l-errors-r1: only exit 0 shows the filesystem does not enforce the lock; a crashed or
    killed probe proves nothing, so it is `FileLockUnconfirmed`, carrying its stderr."""
    monkeypatch.setattr(
        file_lock.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, code, "", "Traceback: boom"),
    )
    with pytest.raises(file_lock.FileLockUnconfirmed, match="boom") as raised:
        with file_lock.exclusive_file_lock(native_herdr_cache / "shared.lock"):
            pytest.fail("unconfirmed ownership yielded")
    assert f"exited {code}" in str(raised.value)


# -- a lock file only its user can touch (2026-12-batch-forge-writes R2, R3) ---------------


import os  # noqa: E402
import stat  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402


def _foreign(monkeypatch, *paths):
    """`os.fstat` reports *paths* (by inode) as another user's; everything else as it is."""
    inodes = {os.stat(p).st_ino for p in paths}
    real = os.fstat

    def fstat(fd):
        st = real(fd)
        if st.st_ino not in inodes:
            return st
        return SimpleNamespace(
            st_mode=st.st_mode, st_ino=st.st_ino, st_dev=st.st_dev, st_nlink=st.st_nlink,
            st_uid=os.geteuid() + 1, st_gid=st.st_gid, st_size=st.st_size,
        )  # fmt: skip

    monkeypatch.setattr(os, "fstat", fstat)


def _mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


def test_an_unsafe_lock_is_a_file_lock_error_and_never_held() -> None:
    assert issubclass(file_lock.FileLockUnsafe, file_lock.FileLockError)
    assert not issubclass(file_lock.FileLockUnsafe, file_lock.FileLockHeld)


@pytest.mark.parametrize("target_exists", [True, False], ids=["existing", "missing"])
def test_a_link_at_the_lock_path_is_refused_and_its_target_untouched(
    native_herdr_cache, target_exists
):
    target = native_herdr_cache / "target"
    if target_exists:
        target.write_text("keep")
        target.chmod(0o644)
    path = native_herdr_cache / "shared.lock"
    path.symlink_to(target)
    with pytest.raises(file_lock.FileLockUnsafe, match="remove it") as raised:
        with file_lock.exclusive_file_lock(path):
            pytest.fail("a link was locked")
    assert str(path) in str(raised.value)
    if target_exists:
        assert target.read_text() == "keep" and _mode(target) == 0o644
    else:
        assert not target.exists()


def test_a_directory_at_the_lock_path_is_refused(native_herdr_cache):
    path = native_herdr_cache / "shared.lock"
    path.mkdir()
    with pytest.raises(file_lock.FileLockUnsafe, match="remove it"):
        with file_lock.exclusive_file_lock(path):
            pytest.fail("a directory was locked")


def test_a_fifo_at_the_lock_path_is_refused_without_blocking(native_herdr_cache):
    path = native_herdr_cache / "shared.lock"
    os.mkfifo(path)
    with pytest.raises(file_lock.FileLockUnsafe, match="remove it"):
        with file_lock.exclusive_file_lock(path):
            pytest.fail("a FIFO was locked")


def test_a_socket_at_the_lock_path_is_refused_naming_it(native_herdr_cache, monkeypatch):
    """p1-r10: Linux fails the open with ENXIO, macOS with EOPNOTSUPP."""
    import socket

    monkeypatch.chdir(native_herdr_cache)  # a socket's path is short; bind it by name
    with socket.socket(socket.AF_UNIX) as server:
        server.bind("s.lock")
        with pytest.raises(file_lock.FileLockUnsafe, match="remove it"):
            file_lock.open_lock_file(native_herdr_cache / "s.lock")


@pytest.mark.parametrize("code", [errno.ELOOP, errno.ENXIO, errno.EISDIR, errno.EOPNOTSUPP])
def test_every_errno_of_a_planted_entry_is_unsafe(native_herdr_cache, monkeypatch, code):
    """The errno each system gives, on whichever system this runs."""
    path = native_herdr_cache / "shared.lock"
    real = os.open

    def refuse(name, *args, **kwargs):
        if name == path.name:
            raise OSError(code, os.strerror(code), name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(os, "open", refuse)
    with pytest.raises(file_lock.FileLockUnsafe, match="remove it"):
        file_lock.open_lock_file(path)


def test_a_second_hard_link_is_refused_and_its_file_untouched(native_herdr_cache):
    victim = native_herdr_cache / "victim"
    victim.write_text("keep")
    victim.chmod(0o644)
    path = native_herdr_cache / "shared.lock"
    os.link(victim, path)
    with pytest.raises(file_lock.FileLockUnsafe, match="remove it"):
        with file_lock.exclusive_file_lock(path):
            pytest.fail("a hard link was locked")
    assert victim.read_text() == "keep" and _mode(victim) == 0o644


@pytest.mark.parametrize("umask", [0o000, 0o022, 0o277])
def test_a_new_directory_and_file_are_private_whatever_the_umask(native_herdr_cache, umask):
    path = native_herdr_cache / "new" / "shared.lock"
    old = os.umask(umask)
    try:
        with file_lock.exclusive_file_lock(path):
            pass
    finally:
        os.umask(old)
    assert _mode(path.parent) == 0o700 and _mode(path) == 0o600


@pytest.mark.parametrize(("loose", "kept"), [(0o775, 0o755), (0o777, 0o755)])
def test_the_user_s_own_loose_directory_loses_group_and_other_write(
    native_herdr_cache, loose, kept
):
    directory = native_herdr_cache / "dir"
    directory.mkdir()
    directory.chmod(loose)
    with file_lock.exclusive_file_lock(directory / "shared.lock"):
        pass
    assert _mode(directory) == kept


@pytest.mark.parametrize("shared", [0o1777, 0o1770])
def test_the_user_s_own_shared_sticky_directory_is_refused_and_left_as_it_is(
    native_herdr_cache, shared
):
    """A sticky directory others may write in (`/tmp` for root) is shared on purpose:
    removing their write would lock them out, so the lock is refused instead."""
    directory = native_herdr_cache / "dir"
    directory.mkdir()
    directory.chmod(shared)
    with pytest.raises(file_lock.FileLockUnsafe, match="shared with other users") as raised:
        with file_lock.exclusive_file_lock(directory / "shared.lock"):
            pytest.fail("a shared directory was used")
    assert str(directory) in str(raised.value)
    assert "use a directory you own that is not shared" in str(raised.value)
    assert list(directory.iterdir()) == [] and _mode(directory) == shared


def test_the_user_s_own_sticky_directory_nobody_else_writes_is_accepted(native_herdr_cache):
    directory = native_herdr_cache / "dir"
    directory.mkdir()
    directory.chmod(0o1700)
    with file_lock.exclusive_file_lock(directory / "shared.lock"):
        pass
    assert _mode(directory) == 0o1700


def test_a_directory_reached_through_a_link_is_judged_by_its_target(native_herdr_cache):
    target, link = native_herdr_cache / "target", native_herdr_cache / "link"
    target.mkdir()
    target.chmod(0o775)
    link.symlink_to(target)
    with file_lock.exclusive_file_lock(link / "shared.lock"):
        pass
    assert _mode(target) == 0o755 and (target / "shared.lock").is_file()


def test_the_user_s_own_loose_file_becomes_private(native_herdr_cache):
    path = native_herdr_cache / "shared.lock"
    path.write_text("")
    path.chmod(0o644)
    with file_lock.exclusive_file_lock(path):
        pass
    assert _mode(path) == 0o600


def test_another_user_s_directory_is_refused_and_nothing_created(native_herdr_cache, monkeypatch):
    directory = native_herdr_cache / "dir"
    directory.mkdir()
    directory.chmod(0o777)
    _foreign(monkeypatch, directory)
    with pytest.raises(file_lock.FileLockUnsafe, match="use a directory you own") as raised:
        with file_lock.exclusive_file_lock(directory / "shared.lock"):
            pytest.fail("another user's directory was used")
    assert str(directory) in str(raised.value)
    assert list(directory.iterdir()) == [] and _mode(directory) == 0o777


def test_another_user_s_file_is_refused_and_left_as_it_is(native_herdr_cache, monkeypatch):
    path = native_herdr_cache / "shared.lock"
    path.write_text("theirs")
    path.chmod(0o644)
    _foreign(monkeypatch, path)
    with pytest.raises(file_lock.FileLockUnsafe, match="remove it"):
        with file_lock.exclusive_file_lock(path):
            pytest.fail("another user's file was locked")
    assert path.read_text() == "theirs" and _mode(path) == 0o644


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write any file")
def test_a_file_this_user_cannot_open_is_refused_naming_it(native_herdr_cache):
    """p1-r2: another user's 0600 or 0644 file fails the open itself, before any judgement."""
    path = native_herdr_cache / "shared.lock"
    path.write_text("theirs")
    path.chmod(0o444)
    with pytest.raises(file_lock.FileLockUnsafe, match="remove it") as raised:
        with file_lock.exclusive_file_lock(path):
            pytest.fail("an unwritable file was locked")
    assert str(path) in str(raised.value)
    assert path.read_text() == "theirs" and _mode(path) == 0o444


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write any directory")
def test_a_directory_of_the_user_s_own_it_cannot_write_is_the_os_error(native_herdr_cache):
    """Nothing stands at the path, so there is no file to remove: the error stays its own."""
    directory = native_herdr_cache / "dir"
    directory.mkdir()
    directory.chmod(0o500)
    try:
        with pytest.raises(PermissionError):
            file_lock.open_lock_file(directory / "shared.lock")
    finally:
        directory.chmod(0o700)


def test_a_file_where_the_lock_directory_should_be_is_refused(native_herdr_cache):
    where = native_herdr_cache / "file"
    where.write_text("keep")
    with pytest.raises(file_lock.FileLockUnsafe, match="is not a directory"):
        file_lock.open_lock_file(where / "shared.lock")
    assert where.read_text() == "keep"


@pytest.mark.parametrize("what", ["directory", "file"])
def test_a_refusal_leaves_no_descriptor_open(native_herdr_cache, what):
    directory = native_herdr_cache / "dir"
    directory.mkdir()
    path = directory / "shared.lock"
    path.write_text("")
    if what == "directory":
        directory.chmod(0o1777)
    else:
        os.link(path, directory / "second")
    before = set(os.listdir("/dev/fd"))
    with pytest.raises(file_lock.FileLockUnsafe) as raised:  # held, so its frames are too
        file_lock.open_lock_file(path)
    assert set(os.listdir("/dev/fd")) == before, raised.value


@pytest.mark.parametrize("swap", ["link", "fifo"])
def test_the_probe_opens_the_path_as_the_lock_was_opened(native_herdr_cache, monkeypatch, swap):
    """R2: a file swapped after it was judged is not followed or waited on by the probe."""
    path, elsewhere = native_herdr_cache / "shared.lock", native_herdr_cache / "elsewhere"
    elsewhere.write_text("")
    real = subprocess.run

    def swapped(*args, **kwargs):
        path.unlink()
        path.symlink_to(elsewhere) if swap == "link" else os.mkfifo(path)
        return real(*args, **kwargs)

    monkeypatch.setattr(file_lock.subprocess, "run", swapped)
    with pytest.raises(file_lock.FileLockUnconfirmed, match="its probe exited"):
        with file_lock.exclusive_file_lock(path):
            pytest.fail("a swapped lock was confirmed")


def test_the_lock_file_is_open_for_reading_too(native_herdr_cache):
    """p2-r1: NFSv4 refuses a shared lock (EBADF) on a descriptor open only for writing."""
    fd = file_lock.open_lock_file(native_herdr_cache / "shared.lock")
    try:
        assert os.read(fd, 1) == b""
        assert os.write(fd, b"x") == 1
    finally:
        os.close(fd)


def test_reading_a_fifo_as_a_note_is_refused_without_blocking(native_herdr_cache):
    """l-tests-r7: naming a lock's holder must not hang on what stands at the note's path."""
    import threading

    path = native_herdr_cache / "note"
    os.mkfifo(path)
    refused = []

    def read() -> None:
        try:
            file_lock.read_own_file(path)
        except file_lock.FileLockUnsafe as exc:
            refused.append(exc)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    reader.join(10)
    assert not reader.is_alive(), "the read waits for a writer"
    assert len(refused) == 1


def test_reading_a_directory_as_a_note_is_refused_and_leaks_no_descriptor(
    native_herdr_cache, monkeypatch
):
    """p1-r3: `fdopen` of a directory raises and leaves its descriptor open."""
    path = native_herdr_cache / "note"
    path.mkdir()
    opened, closed = [], []
    real_open, real_close = os.open, os.close
    monkeypatch.setattr(os, "open", lambda *a, **k: opened.append(real_open(*a, **k)) or opened[-1])
    monkeypatch.setattr(os, "close", lambda fd: closed.append(fd) or real_close(fd))
    with pytest.raises(file_lock.FileLockUnsafe):
        file_lock.read_own_file(path)
    assert len(opened) == 1 and closed == opened


def test_open_lock_file_returns_a_descriptor_of_the_private_file(native_herdr_cache):
    path = native_herdr_cache / "dir" / "x.lock"
    fd = file_lock.open_lock_file(path)
    try:
        st = os.fstat(fd)
        assert stat.S_ISREG(st.st_mode) and st.st_ino == os.stat(path).st_ino
    finally:
        os.close(fd)


def _missing_once(monkeypatch: pytest.MonkeyPatch, times: int) -> None:
    """The first *times* creates of a lock file answer ENOENT, as macOS does in a race."""
    import fr.file_lock as fl

    real, left = os.open, [times]

    def racing(path: object, flags: int, *args: object, **kw: object) -> int:
        if flags & os.O_CREAT and left[0]:
            left[0] -= 1
            raise FileNotFoundError(2, "No such file or directory", str(path))
        return real(path, flags, *args, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(fl.os, "open", racing)


def test_a_create_that_races_another_on_macos_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.file_lock as fl

    _missing_once(monkeypatch, 1)
    os.close(fl.open_lock_file(tmp_path / "x.lock"))
    assert (tmp_path / "x.lock").exists()


def test_a_create_that_never_finds_its_directory_is_the_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.file_lock as fl

    _missing_once(monkeypatch, 1000)
    with pytest.raises(FileNotFoundError):
        fl.open_lock_file(tmp_path / "x.lock")


def test_the_probe_never_reads_frs_own_stdin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r27: a closed terminal as fr's stdin must not keep the probe from starting."""
    import subprocess

    import fr.file_lock as fl

    seen: list[object] = []
    real = subprocess.run

    def run(*args: object, **kw: object) -> object:
        seen.append(kw.get("stdin"))
        return real(*args, **kw)  # type: ignore[call-overload]

    monkeypatch.setattr(fl.subprocess, "run", run)
    with fl.exclusive_file_lock(tmp_path / "x.lock"):
        pass
    assert seen == [subprocess.DEVNULL]
