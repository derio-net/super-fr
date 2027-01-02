"""One reading of every process: pid, parent, start, CPU time and reservation ids (spec
2027-01-batch-custom-compute-budget R6, R7).

The macOS parser is held to `tests/fixtures/compute/ps-darwin-tree.txt`, the
`ps -Eww -axo pid=,ppid=,uid=,lstart=,time=,command=` lines of nine processes captured once on
macOS 27.2 in the C locale and UTC (the venv path replaced), by the user 502: launchd and three
system daemons, whose CPU time is over an hour and over a day, a Python that carries one id with
its environment shown, and below it `/bin/sleep` and `/bin/sh` started with a chain of two ids
that macOS hides, the shell's command holding spaces, the shell's own `sleep`, and a child that
ended and was not collected.

The Linux reader is held to `tests/fixtures/compute/proc-linux/`, the `stat` and `environ` files
captured once in an Ubuntu 24.04 container (kernel 6.8, 100 ticks a second):
`sh` as pid 1; a copy of `sleep` named `a b) (c` carrying one id; a shell carrying two that
collected a busy child (49 ticks) and waits on its own `sleep`; and a `sleep` of another user
whose `environ` could not be read, so it has none.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest
from fr.capacity.cpu_time import parse_ps_tree, read_proc, read_tree
from fr.capacity.host import SampleFailed
from fr.capacity.model import Unread
from fr.capacity.use import Proc, Tree

FIXTURES = Path(__file__).parents[1] / "fixtures" / "compute"
PS = (FIXTURES / "ps-darwin-tree.txt").read_text()
ME = 502
ONE = "cpu-1111111111111111"
TWO = "cpu-2222222222222222"


# -- macOS --------------------------------------------------------------------------------------


def test_the_macos_lines_give_pid_parent_start_cpu_name_and_ids() -> None:
    procs = parse_ps_tree(PS, ME)
    assert not isinstance(procs, Unread)
    assert sorted(procs) == [1, 433, 544, 1570, 90203, 90204, 90205, 90206, 90207]
    python = procs[90203]
    assert (python.ppid, python.name, python.ids) == (90200, "python", (ONE,))
    assert python.start == 1798856408.0  # Sat Jan  2 02:20:08 2027 UTC
    assert python.cpu == pytest.approx(1.52)
    assert procs[90205].ppid == 90203 and procs[90207].ppid == 90205
    assert procs[90205].name == "sh"


def test_macos_cpu_time_over_an_hour_and_a_day_is_read() -> None:
    procs = parse_ps_tree(PS, ME)
    assert not isinstance(procs, Unread)
    assert procs[1].cpu == pytest.approx(134 * 60 + 40.16)
    assert procs[544].cpu == pytest.approx(1822 * 60 + 20.40)  # more than a day


def test_an_environment_macos_hides_carries_no_id() -> None:
    procs = parse_ps_tree(PS, ME)
    assert not isinstance(procs, Unread)
    assert procs[90204].ids == () and procs[90205].ids == () and procs[90207].ids == ()


def test_a_macos_zombie_is_read_as_ended() -> None:
    """l-errors-r3: `ps` lists a child that ended and was not collected as `<defunct>`."""
    procs = parse_ps_tree(PS, ME)
    assert not isinstance(procs, Unread)
    assert [p.pid for p in procs.values() if p.ended] == [90206]
    assert procs[90206].ppid == 90203


def test_an_id_on_another_users_macos_line_is_ignored_and_it_belongs_by_its_parent() -> None:
    """l-security-r2: `ps` shows every user's arguments, and anyone can write an id there."""
    other = f"777 {{}} 501 Sat Jan  2 02:20:09 2027 0:09.00 sh -c : FR_COMPUTE_HOLD={ONE}\n"
    for parent, belongs in ((1, False), (90203, True)):
        procs = parse_ps_tree(PS + other.format(parent), ME)
        assert not isinstance(procs, Unread)
        assert procs[777].ids == () and procs[90203].ids == (ONE,)
        seen = Tree(ONE, 90203, -1)
        seen.step({pid: p for pid, p in procs.items() if pid != 777})
        assert (seen.step(procs).cpu == pytest.approx(9.0)) is belongs


def test_an_entry_cut_short_is_passed_over() -> None:
    procs = parse_ps_tree(PS + "  777     1   502 Sat Dec 26 20:05\n", ME)
    assert not isinstance(procs, Unread)
    assert 777 not in procs and 90203 in procs


def test_an_empty_list_is_unread() -> None:
    assert isinstance(parse_ps_tree("\n", ME), Unread)


def _failing(exc: Exception) -> object:
    def run(_argv: Sequence[str], _timeout: float, _env: Mapping[str, str]) -> str:
        raise exc

    return run


@pytest.mark.parametrize(
    "exc",
    [
        SampleFailed("`ps -Eww -axo pid=,ppid=` exited 1: no"),
        SampleFailed("`ps -Eww -axo pid=,ppid=` did not answer within 10 s"),
    ],
)
def test_a_failure_and_a_timeout_are_unread_with_the_reason(exc: Exception) -> None:
    got = read_tree("darwin", _failing(exc))  # type: ignore[arg-type]
    assert isinstance(got, Unread) and got.reason == str(exc)


def test_ps_runs_in_the_c_locale_and_utc_without_frs_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, object] = {}

    def run(argv: Sequence[str], _timeout: float, env: Mapping[str, str]) -> str:
        seen.update(argv=list(argv), env=dict(env))
        return PS

    monkeypatch.setenv("FR_COMPUTE_HOLD", ONE)
    monkeypatch.setenv("TZ", "Europe/Athens")
    assert not isinstance(read_tree("darwin", run), Unread)
    env = seen["env"]
    assert isinstance(env, dict) and env["TZ"] == "UTC" and "FR_COMPUTE_HOLD" not in env
    assert seen["argv"] == ["ps", "-Eww", "-axo", "pid=,ppid=,uid=,lstart=,time=,command="]


def test_no_reason_holds_a_command_line_or_an_environment() -> None:
    got = parse_ps_tree("garbage SECRET=token\n", ME)
    assert isinstance(got, Unread) and "SECRET" not in got.reason


# -- Linux --------------------------------------------------------------------------------------


def _proc(tmp_path: Path) -> Path:
    proc = tmp_path / "proc"
    shutil.copytree(FIXTURES / "proc-linux", proc)
    return proc


def test_the_linux_files_give_pid_parent_start_cpu_name_ids_and_collected_time(
    tmp_path: Path,
) -> None:
    procs = read_proc(_proc(tmp_path), 100)
    assert not isinstance(procs, Unread)
    assert sorted(procs) == [1, 8, 9, 10, 13]
    odd = procs[8]
    assert (odd.name, odd.ppid, odd.ids) == ("a b) (c", 1, (ONE,))
    assert odd.start == 53160611  # the kernel's ticks since boot: no clock moves it
    assert not odd.ended
    shell = procs[9]
    assert shell.ids == (ONE, TWO) and shell.reaped == pytest.approx(0.49) and shell.cpu == 0
    assert procs[13].ppid == 9 and procs[13].ids == (ONE, TWO)


def test_an_environment_that_cannot_be_read_and_another_users_entry_are_kept(
    tmp_path: Path,
) -> None:
    proc = _proc(tmp_path)
    (proc / "13" / "environ").unlink()
    (proc / "13" / "environ").mkdir()  # reading it fails, as a permission error does
    procs = read_proc(proc, 100)
    assert not isinstance(procs, Unread)
    assert procs[10].ids == () and procs[10].name == "sleep"  # another user's, no environ
    assert procs[13].ids == ()


def test_a_process_gone_between_two_files_is_passed_over(tmp_path: Path) -> None:
    proc = _proc(tmp_path)
    (proc / "8" / "stat").unlink()
    (proc / "77").mkdir()  # gone before its stat was read
    procs = read_proc(proc, 100)
    assert not isinstance(procs, Unread)
    assert 8 not in procs and 77 not in procs and 9 in procs


def test_linux_with_no_process_is_unread(tmp_path: Path) -> None:
    assert isinstance(read_proc(tmp_path / "missing", 100), Unread)
    (tmp_path / "empty").mkdir()
    assert isinstance(read_proc(tmp_path / "empty", 100), Unread)


def test_a_linux_zombie_is_read_as_ended(tmp_path: Path) -> None:
    """p2-r4: a process that ended and was not collected keeps its entry and its time."""
    proc = _proc(tmp_path)
    stat = proc / "10" / "stat"
    stat.write_text(stat.read_text().replace(") S ", ") Z ", 1))
    procs = read_proc(proc, 100)
    assert not isinstance(procs, Unread)
    assert procs[10].ended and not procs[9].ended


def test_a_linux_process_whose_first_thread_ended_has_not_ended(tmp_path: Path) -> None:
    """p2-r15: it shows state Z too, while its other threads go on."""
    proc = _proc(tmp_path)
    stat = proc / "10" / "stat"
    head, tail = stat.read_text().rsplit(") ", 1)
    fields = tail.split()
    fields[0], fields[17] = "Z", "3"
    stat.write_text(f"{head}) {' '.join(fields)}\n")
    procs = read_proc(proc, 100)
    assert not isinstance(procs, Unread)
    assert not procs[10].ended


def test_another_platform_is_unread() -> None:
    assert isinstance(read_tree("sunos5"), Unread)


# -- a real reading ----------------------------------------------------------------------------


def test_a_real_reading_finds_a_child_with_its_parent_start_and_cpu_time() -> None:
    code = "import time\nt = time.process_time()\nwhile time.process_time() - t < 0.3: pass\n"
    code += "print('busy', flush=True)\ntime.sleep(20)\n"
    child = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL
    )
    try:
        assert child.stdout is not None and child.stdout.readline() == "busy\n"
        first, again = read_tree(), read_tree()
        assert not isinstance(first, Unread) and not isinstance(again, Unread), first
        mine = first[child.pid]
        assert mine.ppid == os.getpid() and not mine.ended
        assert again[child.pid].start == mine.start  # the same process in two readings
        assert 0.25 <= mine.cpu < 5
    finally:
        child.kill()
        child.wait()


_BUSY = "import time\nt = time.process_time()\nwhile time.process_time() - t < 1.2: pass\n"
_MIDDLE = f"import subprocess, sys\nsubprocess.run([sys.executable, '-c', {_BUSY!r}])\n"
_OUTER = (
    "import subprocess, sys, time\n"
    f"subprocess.run([sys.executable, '-c', {_MIDDLE!r}])\n"
    "print('done', flush=True)\n"
    "time.sleep(30)\n"
)


def _while_busy(outer: int, seconds: float = 30.0) -> dict[int, Proc]:
    """The first reading in which a grandchild of *outer* has used half a second of CPU
    time, far more than the ticks the test allows."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        got = read_tree()
        if isinstance(got, dict) and any(
            p.cpu >= 0.5 and p.ppid in got and got[p.ppid].ppid == outer for p in got.values()
        ):
            return got
        time.sleep(0.02)
    raise AssertionError(f"no grandchild of {outer} used 0.5 s of CPU time within {seconds:g} s")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="collected time is Linux's")
def test_a_real_tree_is_measured_as_what_it_used() -> None:
    """p2-r1: outer -> middle -> a child busy for about 1.2 s. The middle one and its child end
    between two readings and the outer one collects both: what is measured is what the processes
    used, give or take the clock ticks."""
    tick = 1 / os.sysconf("SC_CLK_TCK")
    outer = subprocess.Popen(
        [sys.executable, "-c", _OUTER], stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL
    )
    try:
        base = read_tree()
        middle = _while_busy(outer.pid)  # the busy child is halfway
        assert outer.stdout is not None and outer.stdout.readline() == "done\n"
        end = read_tree()
    finally:
        outer.kill()
        outer.wait()
    assert isinstance(base, dict) and isinstance(end, dict)
    tree = Tree("cpu-00000000000000a1", outer.pid, -1)
    tree.step(base)
    measured = (tree.step(middle).cpu or 0.0) + (tree.step(end).cpu or 0.0)
    # what the tree used since the base line: all the outer one has now, its own and what it
    # collected, less what the base line showed of it and of every process below it then
    seen_then = [base[outer.pid]]
    for p in seen_then:
        seen_then += [q for q in base.values() if q.ppid == p.pid]
    root = end[outer.pid]
    used = root.cpu + root.reaped - sum(p.cpu + p.reaped for p in seen_then)
    assert used >= 1.0
    assert used - 0.1 <= measured <= used + 3 * tick, (measured, used)
