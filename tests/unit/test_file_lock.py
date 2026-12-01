"""Shared OS-lock infrastructure fails closed on unenforced filesystems."""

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
