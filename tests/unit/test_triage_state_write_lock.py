"""The state-write lock (spec 2026-11-30-queue-followups-2 R12, R13, §F).

One lock per scope state directory, keyed on its resolved path, its file outside the state
directory. A taker that finds it held names the holder once and waits; a timeout and an
unenforced lock are refusals. The holder here is another open of the same lock file (flock
is per open file description, so this process contends with itself), and `sleep` is the
fake that releases it: no test waits in real time.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

import pytest
from fr.file_lock import FileLockError
from fr.triage import operation_lock
from fr.triage.operation_lock import (
    StateLockTimeout,
    StateLockUnenforced,
    state_lock_path,
    state_write_lock,
)


@pytest.fixture(autouse=True)
def _lock_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "locks"
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(root))
    return root


class Clock:
    """A monotonic clock that moves only when `sleep` is called."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _state(tmp_path: Path) -> Path:
    target = tmp_path / "state"
    target.mkdir()
    return target


def test_the_lock_is_taken_at_once_when_free(tmp_path: Path) -> None:
    clock, said = Clock(), []
    with state_write_lock(
        _state(tmp_path), wait=600, say=said.append, what="driver pass",
        clock=clock, sleep=clock.sleep,
    ):  # fmt: skip
        assert state_lock_path(tmp_path / "state").exists()
    assert said == [] and clock.slept == []


def test_the_lock_file_lives_outside_the_state_dir(tmp_path: Path, _lock_dir: Path) -> None:
    target = _state(tmp_path)
    path = state_lock_path(target)
    assert path.parent == _lock_dir and path.name.endswith(".state.lock")
    with state_write_lock(target, wait=0, say=print, what="x"):
        assert sorted(p.name for p in target.iterdir()) == []


def test_the_key_is_the_resolved_target(tmp_path: Path) -> None:
    target = _state(tmp_path)
    link = tmp_path / "link"
    link.symlink_to(target)
    assert state_lock_path(link) == state_lock_path(target)
    with state_write_lock(target, wait=0, say=print, what="driver pass"):
        with pytest.raises(StateLockTimeout):
            state_write_lock(link, wait=0, say=print, what="state import").__enter__()


def test_a_waiter_names_the_holder_once_and_proceeds_when_released(tmp_path: Path) -> None:
    target = _state(tmp_path)
    holder = ExitStack()
    holder.enter_context(state_write_lock(target, wait=0, say=print, what="driver pass"))
    clock, said = Clock(), []

    def sleep(seconds: float) -> None:
        clock.sleep(seconds)
        if len(clock.slept) == 3:  # the holder lets go after a while
            holder.close()

    with state_write_lock(
        target, wait=600, say=said.append, what="state import", clock=clock, sleep=sleep
    ):
        note = operation_lock.state_lock_holder(target)
        assert note is not None and note["what"] == "state import"
    assert len(said) == 1
    assert f"pid {os.getpid()}" in said[0] and "driver pass" in said[0]
    assert clock.slept == [0.5, 0.5, 0.5]
    assert operation_lock.state_lock_holder(target) is None


def test_a_waiter_times_out_with_the_holder_named(tmp_path: Path) -> None:
    target = _state(tmp_path)
    clock, said = Clock(), []
    with state_write_lock(target, wait=0, say=print, what="driver pass"):
        with pytest.raises(StateLockTimeout, match=r"pid \d+ \(driver pass\)"):
            with state_write_lock(
                target, wait=0.5, say=said.append, what="state import",
                clock=clock, sleep=clock.sleep,
            ):  # fmt: skip
                pytest.fail("entered a held lock")
    assert len(said) == 1 and clock.now == 0.5


def test_an_unenforced_lock_refuses_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextmanager
    def unenforced(path: Path) -> Iterator[None]:
        raise FileLockError("filesystem does not enforce lock")
        yield  # pragma: no cover

    monkeypatch.setattr(operation_lock, "exclusive_file_lock", unenforced)
    clock = Clock()
    with pytest.raises(StateLockUnenforced, match="does not enforce"):
        with state_write_lock(
            _state(tmp_path), wait=600, say=print, what="x", clock=clock, sleep=clock.sleep
        ):
            pytest.fail("entered an unenforced lock")
    assert clock.slept == []


def test_a_failure_in_the_body_is_never_read_as_a_lock_failure(tmp_path: Path) -> None:
    target = _state(tmp_path)
    with pytest.raises(FileLockError, match="locked"):
        with state_write_lock(target, wait=0, say=print, what="x"):
            raise FileLockError("locked")
    assert operation_lock.state_lock_holder(target) is None


# ------------------------------------------------------ review fixes (p4-r4 .. p4-r7)


def test_contention_is_judged_by_type_not_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p4-r4: a `FileLockHeld` is waited on whatever its text; any other `FileLockError`
    is unenforced, even one whose text is "locked"."""
    from fr.file_lock import FileLockHeld

    target = _state(tmp_path)

    @contextmanager
    def held(path: Path) -> Iterator[None]:
        raise FileLockHeld("busy")
        yield  # pragma: no cover

    monkeypatch.setattr(operation_lock, "exclusive_file_lock", held)
    clock = Clock()
    with pytest.raises(StateLockTimeout):
        with state_write_lock(target, wait=1, say=print, what="x", clock=clock, sleep=clock.sleep):
            pytest.fail("entered a held lock")
    assert clock.slept == [0.5, 0.5]

    @contextmanager
    def other(path: Path) -> Iterator[None]:
        raise FileLockError("locked")
        yield  # pragma: no cover

    monkeypatch.setattr(operation_lock, "exclusive_file_lock", other)
    with pytest.raises(StateLockUnenforced):
        with state_write_lock(target, wait=600, say=print, what="x"):
            pytest.fail("entered an unenforced lock")


def _unconfirmed(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.file_lock import FileLockUnconfirmed

    @contextmanager
    def unconfirmed(path: Path) -> Iterator[None]:
        raise FileLockUnconfirmed("cannot confirm the lock: its probe failed (timed out)")
        yield  # pragma: no cover

    monkeypatch.setattr(operation_lock, "exclusive_file_lock", unconfirmed)
    monkeypatch.setattr(operation_lock, "_sleep", lambda s: pytest.fail("waited"))


def test_an_unconfirmed_lock_is_its_own_refusal_never_a_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p4-r5: a probe that timed out or failed is `StateLockUnconfirmed` (a TriageError, so
    an import refuses with exit 2), raised at once."""
    from fr.triage.errors import TriageError

    _unconfirmed(monkeypatch)
    with pytest.raises(operation_lock.StateLockUnconfirmed, match="cannot confirm") as raised:
        with state_write_lock(_state(tmp_path), wait=600, say=print, what="state import"):
            pytest.fail("entered an unconfirmed lock")
    assert isinstance(raised.value, TriageError)


def test_an_unconfirmed_lock_is_a_transient_state_lock_failure_for_a_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.drive_errors import TransientPassFailure

    _unconfirmed(monkeypatch)
    with pytest.raises(TransientPassFailure) as raised:
        operation_lock.pass_state_lock(_state(tmp_path), yes=True, say=print)
    assert raised.value.cause == "state-lock" and "cannot confirm" in raised.value.message


def test_a_failed_holder_note_releases_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p4-r6: a note that cannot be written closes the stack, so the lock is not kept."""
    target = _state(tmp_path)

    def broken(path: Path, text: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(operation_lock, "write_text_atomic", broken)
    with pytest.raises(operation_lock.StateLockUnconfirmed, match="disk full"):
        with state_write_lock(target, wait=0, say=print, what="x"):
            pytest.fail("entered with no note")
    monkeypatch.undo()
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(tmp_path / "locks"))
    with state_write_lock(target, wait=0, say=print, what="x"):  # free again
        pass


def test_the_holder_note_is_written_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = _state(tmp_path)
    written: list[Path] = []
    real = operation_lock.write_text_atomic

    def spy(path: Path, text: str) -> None:
        written.append(path)
        real(path, text)

    monkeypatch.setattr(operation_lock, "write_text_atomic", spy)
    with state_write_lock(target, wait=0, say=print, what="x"):
        pass
    assert written == [state_lock_path(target).with_suffix(".holder")]


def test_a_dead_pid_is_never_named_the_holder(tmp_path: Path) -> None:
    """p4-r6: a note left by a process that is gone names nobody."""
    import json
    import subprocess
    import sys

    target = _state(tmp_path)
    gone = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                          capture_output=True, text=True, check=True)  # fmt: skip
    note = state_lock_path(target).with_suffix(".holder")
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(json.dumps({"pid": int(gone.stdout), "what": "driver pass", "since": "x"}))
    assert operation_lock.state_lock_holder(target) is None
    note.write_text(json.dumps({"pid": os.getpid(), "what": "driver pass", "since": "x"}))
    assert operation_lock.state_lock_holder(target) == {
        "pid": os.getpid(),
        "what": "driver pass",
        "since": "x",
    }


def test_the_key_is_the_directory_identity_through_a_symlink(tmp_path: Path) -> None:
    """p4-r7: a symlink to the state directory is the same lock."""
    target = _state(tmp_path)
    link = tmp_path / "elsewhere"
    link.symlink_to(target)
    assert state_lock_path(link) == state_lock_path(target)


def _case_insensitive(path: Path) -> bool:
    return (path.parent / path.name.swapcase()).exists()


def test_the_key_folds_a_case_differing_path_on_a_case_insensitive_fs(tmp_path: Path) -> None:
    """p4-r7: `--dir ~/State` and `--dir ~/state` name one directory on macOS's default
    filesystem, so they are one lock."""
    target = tmp_path / "State"
    target.mkdir()
    if not _case_insensitive(target):
        pytest.skip("this test filesystem is case-sensitive: the two spellings are two dirs")
    other = tmp_path / "state"
    assert state_lock_path(other) == state_lock_path(target)
    with state_write_lock(target, wait=0, say=print, what="driver pass"):
        with pytest.raises(StateLockTimeout):
            with state_write_lock(other, wait=0, say=print, what="state import"):
                pytest.fail("two locks for one directory")


def test_a_missing_state_dir_is_keyed_on_its_path_and_never_created(tmp_path: Path) -> None:
    """p4-r7: a take creates nothing (a refused import leaves no directory behind); a
    directory that does not exist yet is keyed on its resolved path."""
    target = tmp_path / "fresh" / "state"
    with state_write_lock(target, wait=0, say=print, what="state import"):
        assert not target.exists()
        with pytest.raises(StateLockTimeout):
            with state_write_lock(target, wait=0, say=print, what="driver pass"):
                pytest.fail("two locks for one path")
    assert not target.exists()


# ----------------------------------------------- re-entrant driver holds (p4-r2)


def test_a_driver_hold_nested_in_one_of_this_thread_is_a_no_op(tmp_path: Path) -> None:
    """p4-r2: the lock is not re-entrant (flock is per open file description), so a driver
    write inside a driver hold of the same thread takes nothing, and the outer hold stays
    held until it ends."""
    target = _state(tmp_path)
    with operation_lock.driver_state_lock(target, say=print, what="driver pass"):
        with operation_lock.driver_state_lock(target, say=print, what="lease renewal"):
            assert operation_lock.state_lock_holder(target)["what"] == "driver pass"
        with operation_lock.pass_state_lock(target, yes=True, say=print):
            pass
        with pytest.raises(StateLockTimeout):  # still held: the nested ones let nothing go
            with state_write_lock(target, wait=0, say=print, what="state import"):
                pytest.fail("the outer hold was released")
    with state_write_lock(target, wait=0, say=print, what="state import"):
        pass


def test_a_driver_hold_never_nests_into_an_import_hold(tmp_path: Path) -> None:
    """An import's hold is no driver hold: a driver take beside it contends."""
    target = _state(tmp_path)
    clock = Clock()
    with state_write_lock(target, wait=0, say=print, what="state import"):
        with pytest.raises(StateLockTimeout):
            with operation_lock.driver_state_lock(target, say=print, what="lease renewal", wait=0):
                pytest.fail("a driver write ran inside an import")
    assert clock.slept == []


def test_a_driver_hold_of_another_thread_contends(tmp_path: Path) -> None:
    import threading

    target = _state(tmp_path)
    seen: list[str] = []

    def other() -> None:
        try:
            with operation_lock.driver_state_lock(target, say=print, what="t", wait=0):
                seen.append("entered")
        except StateLockTimeout:
            seen.append("held")

    with operation_lock.driver_state_lock(target, say=print, what="driver pass"):
        thread = threading.Thread(target=other)
        thread.start()
        thread.join()
    assert seen == ["held"]


def test_an_unwritable_lock_root_is_an_unenforced_lock_naming_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r2: a lock root that cannot be made is `StateLockUnenforced`, naming the
    path and FR_TRIAGE_LOCK_DIR, never a raw OSError out of the take."""
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a directory")
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(blocker / "locks"))
    with pytest.raises(StateLockUnenforced) as raised:
        with state_write_lock(_state(tmp_path), wait=0, say=print, what="x"):
            pytest.fail("entered with no lock")
    assert str(blocker / "locks") in str(raised.value)
    assert "FR_TRIAGE_LOCK_DIR" in str(raised.value)


def test_an_unwritable_lock_root_refuses_a_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.drive_errors import DriverRefusal

    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(blocker))
    with pytest.raises(DriverRefusal) as raised:
        operation_lock.pass_state_lock(_state(tmp_path), yes=True, say=print)
    assert raised.value.cause == "state-lock"


# -- a lock file only its user can touch (2026-12-batch-forge-writes R2-R4) ----------------


def _plant_link(path: Path) -> Path:
    """A link at *path* to a file of the test's own, which no lock may touch."""
    path.parent.mkdir(parents=True, exist_ok=True)
    target = path.parent.parent / "elsewhere"
    target.write_text("keep")
    path.symlink_to(target)
    return target


def test_an_unsafe_lock_is_unenforced_at_once_naming_the_directory(
    tmp_path: Path, _lock_dir: Path
) -> None:
    target = _state(tmp_path)
    kept = _plant_link(state_lock_path(target))
    clock = Clock()
    with pytest.raises(StateLockUnenforced) as raised:
        with state_write_lock(
            target, wait=600, say=print, what="x", clock=clock, sleep=clock.sleep
        ):
            pytest.fail("entered with an unsafe lock")
    assert clock.slept == [] and kept.read_text() == "keep"
    assert str(_lock_dir) in str(raised.value) and "FR_TRIAGE_LOCK_DIR" in str(raised.value)


def _note(target: Path) -> str:
    import json

    return json.dumps({"pid": os.getpid(), "what": "planted", "since": "now"})


def test_a_holder_note_that_is_a_link_names_an_unnamed_holder(tmp_path: Path) -> None:
    target = _state(tmp_path)
    note = operation_lock._note_path(target)
    note.parent.mkdir(parents=True, exist_ok=True)
    real = tmp_path / "real-note"
    real.write_text(_note(target))
    note.symlink_to(real)
    assert operation_lock.state_lock_holder(target) is None
    assert operation_lock._holder_text(target) == "an unnamed holder"


def test_another_user_s_holder_note_names_an_unnamed_holder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    target = _state(tmp_path)
    note = operation_lock._note_path(target)
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(_note(target))
    assert operation_lock.state_lock_holder(target) is not None  # the user's own is read
    ino, real = note.stat().st_ino, os.fstat

    def fstat(fd: int) -> object:
        st = real(fd)
        if st.st_ino != ino:
            return st
        return SimpleNamespace(st_mode=st.st_mode, st_ino=ino, st_nlink=1, st_uid=os.geteuid() + 1)

    monkeypatch.setattr(os, "fstat", fstat)
    assert operation_lock._holder_text(target) == "an unnamed holder"


def _blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A FR_TRIAGE_LOCK_DIR that cannot be made: an `OSError` of the open."""
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a directory")
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(blocker / "locks"))


@pytest.mark.parametrize("why", ["unsafe", "oserror"])
def test_a_replacement_lock_that_cannot_be_used_names_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, why: str
) -> None:
    from fr.triage.errors import TriageError

    target = _state(tmp_path)
    if why == "unsafe":
        _plant_link(operation_lock.lock_root() / f"{operation_lock._key(target)}.lock")
    else:
        _blocked(tmp_path, monkeypatch)
    path = operation_lock.lock_root() / f"{operation_lock._key(target)}.lock"
    with pytest.raises(TriageError, match="FR_TRIAGE_LOCK_DIR") as raised:
        with operation_lock.replacement_scope_lock(target):
            pytest.fail("entered with no lock")
    assert f"cannot take the scope replacement lock {path}: " in str(raised.value)


def test_a_held_replacement_lock_names_the_other_fr_and_no_other_directory(
    tmp_path: Path,
) -> None:
    """l-errors-r1: with another lock directory both replacements would run at once."""
    from fr.triage.errors import TriageError

    target = _state(tmp_path)
    with operation_lock.replacement_scope_lock(target):
        with pytest.raises(TriageError, match="another fr is replacing a batch") as raised:
            with operation_lock.replacement_scope_lock(target):
                pytest.fail("entered a held lock")
    assert "FR_TRIAGE_LOCK_DIR" not in str(raised.value)


@pytest.mark.parametrize("take", ["move_lock", "replacement"])
def test_a_lock_that_cannot_be_confirmed_says_to_run_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, take: str
) -> None:
    import subprocess

    from fr import file_lock
    from fr.triage import state_home
    from fr.triage.errors import TriageError

    def slow(*_: object, **__: object) -> None:
        raise subprocess.TimeoutExpired("probe", 5)

    target = _state(tmp_path)
    monkeypatch.setattr(file_lock.subprocess, "run", slow)
    with pytest.raises(TriageError, match="cannot confirm the lock.*run the command again") as got:
        with (
            state_home._move_lock(tmp_path / "cache" / "scope")
            if take == "move_lock"
            else operation_lock.replacement_scope_lock(target)
        ):
            pytest.fail("entered an unconfirmed lock")
    assert "FR_TRIAGE_LOCK_DIR" not in str(got.value)


@pytest.mark.parametrize("take", ["move_lock", "replacement"])
def test_an_error_of_the_work_under_the_lock_is_not_told_as_the_lock_s(
    tmp_path: Path, take: str
) -> None:
    """l-tests-r5: a full disk during the move is no reason to change the lock directory."""
    import errno

    from fr.triage import state_home

    target, full = _state(tmp_path), OSError(errno.ENOSPC, "No space left on device")
    with pytest.raises(OSError) as raised:
        with (
            state_home._move_lock(tmp_path / "cache" / "scope")
            if take == "move_lock"
            else operation_lock.replacement_scope_lock(target)
        ):
            raise full
    assert raised.value is full


@pytest.mark.parametrize("why", ["unsafe", "oserror"])
@pytest.mark.parametrize("take", ["hold_shared", "move_lock"])
def test_a_move_lock_that_cannot_be_used_names_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, why: str, take: str
) -> None:
    from fr.triage import state_home
    from fr.triage.errors import TriageError

    cache = tmp_path / "cache" / "scope"
    if why == "unsafe":
        _plant_link(state_home._move_lock_path(cache))
    else:
        _blocked(tmp_path, monkeypatch)
    try:
        with pytest.raises(TriageError, match="FR_TRIAGE_LOCK_DIR"):
            if take == "hold_shared":
                state_home.hold_shared(cache)
            else:
                with state_home._move_lock(cache):
                    pytest.fail("moved with no lock")
    finally:
        state_home.release_shared()


@pytest.mark.parametrize("take", ["hold_shared", "move_lock", "replacement", "state_write"])
def test_a_filesystem_that_cannot_lock_is_a_refusal_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, take: str
) -> None:
    """`flock` failing with no contention (ENOTSUP, ENOLCK) is a refusal naming the
    variable, never a traceback and never a wait; the lock file's descriptor is closed."""
    import errno
    import fcntl

    from fr.triage import state_home
    from fr.triage.errors import TriageError

    def flock(fd: object, op: int) -> None:
        raise OSError(errno.ENOTSUP, "Operation not supported")

    def sleep(seconds: float) -> None:
        pytest.fail("waited on a filesystem that cannot lock")

    cache, target = tmp_path / "cache" / "scope", _state(tmp_path)
    monkeypatch.setattr(fcntl, "flock", flock)
    monkeypatch.setattr(state_home.time, "sleep", sleep)
    before = set(os.listdir("/dev/fd"))
    try:
        with pytest.raises(TriageError, match="FR_TRIAGE_LOCK_DIR") as raised:
            if take == "hold_shared":
                state_home.hold_shared(cache)
            elif take == "move_lock":
                with state_home._move_lock(cache):
                    pytest.fail("moved with no lock")
            elif take == "replacement":
                with operation_lock.replacement_scope_lock(target):
                    pytest.fail("entered with no lock")
            else:
                with state_write_lock(target, wait=60, say=print, what="x", sleep=sleep):
                    pytest.fail("wrote with no lock")
    finally:
        state_home.release_shared()
    if take == "hold_shared":
        assert str(raised.value).startswith("cannot take the move lock ")
    assert "Operation not supported" in str(raised.value)
    assert set(os.listdir("/dev/fd")) == before


def test_an_empty_lock_dir_setting_means_the_default_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import state_home

    home, cwd = tmp_path / "home", tmp_path / "cwd"
    home.mkdir()
    cwd.mkdir()
    cwd.chmod(0o775)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", "")
    monkeypatch.chdir(cwd)
    target = _state(tmp_path)
    default = home / ".cache" / "fr" / "triage-locks"
    try:
        with operation_lock.replacement_scope_lock(target):
            pass
        with state_write_lock(target, wait=0, say=print, what="x"):
            pass
        with state_home._move_lock(tmp_path / "scope"):
            pass
        state_home.hold_shared(tmp_path / "scope")
    finally:
        state_home.release_shared()
    assert list(cwd.iterdir()) == [] and (cwd.stat().st_mode & 0o777) == 0o775
    assert {p.suffix for p in default.iterdir()} >= {".lock"}
    assert operation_lock.lock_root() == default
