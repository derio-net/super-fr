"""Is anything of a CPU reservation left (spec 2026-12-batch-compute-admission R9, R10).

The macOS reader is held to `tests/fixtures/compute/ps-darwin.txt`, the `ps -Eww -axo
pid=,command=` lines of four processes captured once on macOS 27.2 (the venv path replaced):
a Python carrying a chain of two ids, one carrying an id one digit longer, `/bin/sleep`
started with an id that macOS does not show, and a Python carrying none.
"""

from __future__ import annotations

import fcntl
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.capacity.alive import Processes, judge, lock_state, parse_ps, read_linux, read_processes
from fr.capacity.host import SampleFailed
from fr.capacity.model import Hold, Unread
from fr.file_lock import open_lock_file

FIXTURE = Path(__file__).parents[1] / "fixtures" / "compute" / "ps-darwin.txt"
T0 = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
ID = "cpu-00000000000000a1"


def _hold(hold_id: str = ID, container: bool = False) -> Hold:
    return Hold(
        id=hold_id,
        parent=None,
        command="make",
        tool="make",
        directory="/w",
        asked=4,
        least=2,
        granted=4,
        jobs=4,
        container=container,
        own=False,
        granted_at=T0,
    )


def _until(condition: Callable[[], bool], what: str, seconds: float = 20.0) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"not within {seconds:g} s: {what}")
        time.sleep(0.05)


# -- the lock file ------------------------------------------------------------------------------


def test_a_held_lock_is_held_and_a_released_one_free(tmp_path: Path) -> None:
    path = tmp_path / f"{ID}.lock"
    fd = open_lock_file(path)
    fcntl.flock(fd, fcntl.LOCK_EX)
    assert lock_state(path) == "held"
    os.close(fd)
    assert lock_state(path) == "free"


def test_a_missing_lock_file_is_unknown_and_nothing_is_created(tmp_path: Path) -> None:
    path = tmp_path / "compute" / f"{ID}.lock"
    got = lock_state(path)
    assert isinstance(got, Unread) and "missing" in got.reason
    assert not path.parent.exists()
    (tmp_path / "compute").mkdir()
    assert isinstance(lock_state(path), Unread)
    assert not path.exists()


def test_a_link_at_the_lock_path_is_unknown_and_left_as_it_is(tmp_path: Path) -> None:
    target = tmp_path / "elsewhere"
    target.write_text("keep")
    path = tmp_path / f"{ID}.lock"
    path.symlink_to(target)
    got = lock_state(path)
    assert isinstance(got, Unread) and str(path) in got.reason
    assert path.is_symlink() and target.read_text() == "keep"


def test_a_checked_lock_file_keeps_its_mode(tmp_path: Path) -> None:
    path = tmp_path / f"{ID}.lock"
    path.touch()
    path.chmod(0o644)
    assert lock_state(path) == "free"
    assert path.stat().st_mode & 0o777 == 0o644


def test_another_users_file_is_unknown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / f"{ID}.lock"
    path.write_text("")
    path.chmod(0o600)
    monkeypatch.setattr(os, "geteuid", lambda: os.getuid() + 1)
    got = lock_state(path)
    assert isinstance(got, Unread) and "another user's" in got.reason


# -- judging one hold ---------------------------------------------------------------------------


def _carrying(*pairs: tuple[int, str]) -> Processes:
    return {pid: tuple(chain.split(",")) for pid, chain in pairs}


NOBODY: Processes = {}


def test_a_held_lock_is_running() -> None:
    got = judge(_hold(), "held", (), ())
    assert got.state == "running"


def test_a_free_lock_and_no_carrier_twice_is_ended() -> None:
    got = judge(_hold(), "free", (NOBODY, NOBODY), ())
    assert got.state == "ended"


@pytest.mark.parametrize(
    "readings",
    [
        (_carrying((41, ID)), NOBODY),
        (NOBODY, _carrying((42, f"cpu-00000000000000ff,{ID}"))),
    ],
)
def test_a_carrier_in_either_reading_is_running_with_its_pid(
    readings: tuple[Processes, Processes],
) -> None:
    got = judge(_hold(), "free", readings, ())
    assert got.state == "running" and got.pids in ((41,), (42,))


@pytest.mark.parametrize(
    "reading",
    [
        Unread(reason="ps exited 1: boom"),
        Unread(reason="`ps` did not answer within 10 s"),
        Unread(reason="ps printed nothing"),
    ],
)
def test_a_reader_that_cannot_answer_is_unknown_with_its_reason(reading: Unread) -> None:
    got = judge(_hold(), "free", (NOBODY, reading), ())
    assert got.state == "unknown" and reading.reason in got.reason


def test_a_missing_lock_and_no_carrier_is_unknown() -> None:
    got = judge(_hold(), Unread(reason="its lock file is missing"), (NOBODY, NOBODY), ())
    assert got.state == "unknown" and "missing" in got.reason


def test_a_container_hold_with_a_free_lock_that_never_returned_is_unknown() -> None:
    got = judge(_hold(container=True), "free", (NOBODY, NOBODY), ())
    assert got.state == "unknown" and "container" in got.reason


def test_a_hold_with_a_nested_hold_left_is_running() -> None:
    got = judge(_hold(), "free", (NOBODY, NOBODY), ("cpu-00000000000000b2",))
    assert got.state == "running" and "cpu-00000000000000b2" in got.reason


# -- the readers --------------------------------------------------------------------------------


def test_the_macos_reader_reads_the_captured_ps_text() -> None:
    got = parse_ps(FIXTURE.read_text())
    assert not isinstance(got, Unread)
    pids = [int(line.split()[0]) for line in FIXTURE.read_text().splitlines()]
    chain, longer, _sleep, _none = pids
    assert got == {
        chain: ("cpu-1111111111111111", "cpu-2222222222222222"),
        longer: ("cpu-33333333333333330",),
    }
    assert judge(_hold("cpu-2222222222222222"), "free", (got, got), ()).pids == (chain,)
    assert judge(_hold("cpu-1111111111111111"), "free", (got, got), ()).pids == (chain,)
    assert judge(_hold("cpu-3333333333333333"), "free", (got, got), ()).state == "ended"
    assert judge(_hold("cpu-4444444444444444"), "free", (got, got), ()).state == "ended"


def test_ps_that_prints_nothing_is_unread() -> None:
    assert isinstance(parse_ps(""), Unread)


def test_the_macos_reader_runs_ps_without_the_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Mapping[str, str]] = []

    def run(argv: Sequence[str], timeout: float, env: Mapping[str, str]) -> str:
        seen.append(env)
        assert list(argv) == ["ps", "-Eww", "-axo", "pid=,command="]
        return FIXTURE.read_text()

    monkeypatch.setenv("FR_COMPUTE_HOLD", ID)
    monkeypatch.setenv("FR_COMPUTE_CPUS", "3")
    got = read_processes("darwin", run=run)
    assert not isinstance(got, Unread)
    assert not any(k.startswith("FR_COMPUTE_") for k in seen[0])


def test_a_failing_ps_is_unread() -> None:
    def run(argv: Sequence[str], timeout: float, env: Mapping[str, str]) -> str:
        raise SampleFailed("`ps -Eww -axo pid=,command=` did not answer within 10 s")

    got = read_processes("darwin", run=run)
    assert isinstance(got, Unread) and "did not answer" in got.reason


def _environ(proc: Path, pid: int, *pairs: str) -> None:
    (proc / str(pid)).mkdir(parents=True)
    (proc / str(pid) / "environ").write_bytes(b"\0".join(p.encode() for p in pairs) + b"\0")


def test_the_linux_reader_over_a_proc_tree(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    _environ(proc, 10, "PATH=/bin", f"FR_COMPUTE_HOLD=cpu-00000000000000ff,{ID}")
    _environ(proc, 11, "PATH=/bin")
    _environ(proc, 12, f"FR_COMPUTE_HOLD={ID}0")
    _environ(proc, 13, f"FR_COMPUTE_HOLD={ID}")
    (proc / "13" / "environ").chmod(0)  # one that cannot be read is passed over
    (proc / "self").mkdir()
    (proc / "meminfo").write_text("")
    got = read_linux(proc)
    assert not isinstance(got, Unread)
    if os.geteuid() != 0:
        assert 13 not in got
    assert got[10] == ("cpu-00000000000000ff", ID) and got[12] == (f"{ID}0",)
    assert 11 not in got
    assert judge(_hold(), "free", (got, got), ()).pids == (10,)


def test_the_linux_reader_leaves_other_users_processes_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    proc = tmp_path / "proc"
    _environ(proc, 10, f"FR_COMPUTE_HOLD={ID}")
    monkeypatch.setattr(os, "geteuid", lambda: os.getuid() + 1)
    assert isinstance(read_linux(proc), Unread)


def test_a_proc_tree_that_cannot_be_listed_is_unread(tmp_path: Path) -> None:
    got = read_linux(tmp_path / "none")
    assert isinstance(got, Unread) and "none" in got.reason


def test_a_proc_tree_with_no_readable_process_is_unread(tmp_path: Path) -> None:
    (tmp_path / "proc").mkdir()
    assert isinstance(read_linux(tmp_path / "proc"), Unread)


def test_another_system_is_unread() -> None:
    got = read_processes("sunos5")
    assert isinstance(got, Unread) and "sunos5" in got.reason


# -- real processes, on whichever system the test runs ----------------------------------------

_LAUNCHER = """
import fcntl, os, subprocess, sys, time
fd = os.open(sys.argv[1], os.O_RDWR)
fcntl.flock(fd, fcntl.LOCK_EX)
env = {"PATH": os.environ.get("PATH", ""), "FR_COMPUTE_HOLD": sys.argv[2]}
child = (
    "import os, sys, time\\n"
    "os.closerange(3, 4096)\\n"
    "os.setsid()\\n"
    "open(sys.argv[1], 'w').write(str(os.getpid()))\\n"
    "time.sleep(120)\\n"
)
subprocess.Popen([sys.executable, "-c", child, sys.argv[3]], env=env)
time.sleep(120)
"""


def _gone(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def test_a_child_with_its_files_closed_keeps_the_hold_after_its_launcher_was_killed(
    tmp_path: Path,
) -> None:
    lock = tmp_path / f"{ID}.lock"
    os.close(open_lock_file(lock))
    started = tmp_path / "child.pid"
    launcher = subprocess.Popen([sys.executable, "-c", _LAUNCHER, str(lock), ID, str(started)])
    child = 0
    try:
        _until(lambda: started.exists() and started.read_text().isdigit(), "the child started")
        child = int(started.read_text())
        _until(lambda: lock_state(lock) == "held", "the launcher holds the lock")
        os.kill(launcher.pid, signal.SIGKILL)
        launcher.wait(20)
        assert lock_state(lock) == "free"
        readings = (read_processes(), read_processes())
        got = judge(_hold(), lock_state(lock), readings, ())
        assert got.state == "running" and child in got.pids, got
        os.kill(child, signal.SIGTERM)
        _until(lambda: _gone(child), "the child ended")
        got = judge(_hold(), lock_state(lock), (read_processes(), read_processes()), ())
        assert got.state == "ended", got
    finally:
        if launcher.poll() is None:
            launcher.kill()
            launcher.wait(20)
        if child and not _gone(child):
            os.kill(child, signal.SIGKILL)


def test_the_readers_own_process_carries_no_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FR_COMPUTE_HOLD", "cpu-00000000000000c3")
    got = read_processes()
    assert not isinstance(got, Unread), got
    assert not [pid for pid, ids in got.items() if "cpu-00000000000000c3" in ids]
