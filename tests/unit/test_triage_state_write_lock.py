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
