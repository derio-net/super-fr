"""The helper beside a command started with `fr hosts run` (spec
2027-01-batch-custom-compute-budget R5, R9, R11, R13).

The loop runs on a made-up clock with made-up readings. The start, stderr and the end run with
real processes, each in the test's own ledger (budget 9, one command at most 5). Two tests wait
until the helper ended by itself; after every test tests/conftest.py ends a helper that is still
there, and each test ends every other process it started."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import select
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.capacity import watch as watch_mod
from fr.capacity.alive import lock_state
from fr.capacity.ledger import ledger_dir
from fr.capacity.model import Unread
from fr.capacity.use import Proc, Use
from fr.capacity.use_file import FAILED, read_use
from fr.capacity.watch import EndOf, Watch, _holds, start

from tests.unit.compute_helpers import a_hold, held, no_helper_left

PY = sys.executable
ID = "cpu-00000000000000a1"
BOXED = "cpu-00000000000000b2"
ROOT = 100
OWN = 999


# -- the loop, on a made-up clock ---------------------------------------------------------------


class Fake:
    """A clock that waits and readings that cost *cost* seconds; the command ends at *ends*."""

    def __init__(self, readings: list[dict[int, Proc] | Unread], cost: float = 0.1) -> None:
        self.now = 0.0
        self.readings = readings
        self.cost = cost
        self.ends = float("inf")
        self.spent = 0.0
        self.taken: list[float] = []
        self.said: list[str] = []
        self.writes = True
        self.records: list[tuple[Use, float]] = []
        self.holds: Callable[[], object] = lambda: ()

    def read(self) -> dict[int, Proc] | Unread:
        assert len(self.taken) < 1000, "it does not end"
        self.taken.append(self.now)
        self.now += self.cost
        self.spent += self.cost
        return self.readings.pop(0) if len(self.readings) > 1 else self.readings[0]

    def wait(self, seconds: float) -> bool:
        if self.now + seconds >= self.ends:
            self.now = max(self.now, self.ends)
            return True
        self.now += seconds
        return False

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def say(self, line: str) -> bool:
        if self.now >= self.ends:  # as the helper's own
            return False
        if self.writes:
            self.said.append(line)
        return self.writes

    def watch(self, window: int = 60) -> Watch:
        return Watch(
            hold=ID,
            root=ROOT,
            granted=1,
            name="sweep",
            most=5,
            window=window,
            own=OWN,
            read=self.read,
            holds=lambda: self.holds(),  # type: ignore[arg-type, return-value]
            wait=self.wait,
            sleep=self.sleep,
            clock=lambda: self.now,
            say=self.say,
            record=lambda use, interval: self.records.append((use, interval)),
        )


def _tree(cpu: float, *workers: int) -> dict[int, Proc]:
    procs = [Proc(ROOT, 1, 0.0, 0.0, "sweep")]
    procs += [Proc(w, ROOT, 0.0, cpu, "node") for w in workers]
    return {p.pid: p for p in procs}


class Busy:
    """Readings of a command whose three workers use *rate* CPUs each until *idle*, and nothing
    after it, one reading per call."""

    def __init__(self, fake: Fake, rate: float, idle: float = float("inf")) -> None:
        self.fake = fake
        self.rate = rate
        self.idle = idle

    def __call__(self) -> dict[int, Proc]:
        self.fake.taken.append(self.fake.now)
        t = self.fake.now
        self.fake.now += self.fake.cost
        self.fake.spent += self.fake.cost
        if t >= self.fake.ends:
            return {}
        return _tree(self.rate * min(t, self.idle), 201, 202, 203)


def test_readings_every_10_seconds_a_line_when_over_and_one_when_back() -> None:
    fake = Fake([{}])
    fake.read = Busy(fake, 1.0, idle=100.0)  # type: ignore[method-assign]
    fake.ends = 300.0
    watch = fake.watch()
    ended = watch.run()
    assert ended == "nothing left"
    gaps = [b - a for a, b in zip(fake.taken, fake.taken[1:], strict=False) if b < 290]
    assert gaps and min(gaps) == pytest.approx(10.0)
    assert len(fake.said) == 2
    assert "is over its grant for 1m: uses at least 3.0 CPUs of 1 granted" in fake.said[0]
    assert "is back within its grant: uses at least 0.0 CPUs of 1 granted" in fake.said[1]
    assert 300.0 in fake.taken  # a reading at once when it ended
    states = [use.state for use, _ in fake.records]
    assert "over" in states and states[states.index("over") :].count("within") >= 1


def test_a_warning_the_pipe_did_not_take_is_tried_at_the_next_reading() -> None:
    """p2-r6, through the loop: the first try is dropped, the next reading writes it."""
    fake = Fake([{}])
    fake.read = Busy(fake, 1.0)  # type: ignore[method-assign]
    fake.ends = 90.0
    tries: list[float] = []

    def full_once(line: str) -> bool:
        tries.append(fake.now)
        if len(tries) == 1:
            return False
        fake.said.append(line)
        return True

    watch = fake.watch()
    watch.say = full_once
    watch.run()
    assert len(tries) == 2 and len(fake.said) == 1 and tries[1] - tries[0] == pytest.approx(10)


def test_it_reads_at_once_when_the_command_ends_and_ends_when_nothing_is_left() -> None:
    fake = Fake([{}])
    busy = Busy(fake, 1.0)
    fake.read = busy  # type: ignore[method-assign]
    fake.ends = 30.0  # before the window is full
    assert fake.watch().run() == "nothing left"
    assert fake.taken[-2] == pytest.approx(30.0)  # a reading at once when it ends
    assert fake.taken[-1] - fake.taken[-2] == pytest.approx(20 * fake.cost)


def test_it_measures_on_while_what_the_command_left_works() -> None:
    """l-tests-r1: the command ends at 30 s, its three busy workers at 200 s. That no line is
    written then is `say`'s, below, and the host-overuse scenario's."""
    fake = Fake([{}])
    fake.ends = 30.0

    def read() -> dict[int, Proc]:
        now = fake.now
        fake.taken.append(now)
        fake.now += fake.cost
        procs = _tree(now, 201, 202, 203) if now < 200 else {}
        if now >= fake.ends:
            procs.pop(ROOT, None)
        return procs

    fake.read = read  # type: ignore[method-assign]
    assert fake.watch().run() == "nothing left"
    assert fake.taken[-2] >= 200.0
    assert "over" in [use.state for use, _ in fake.records]


def test_a_nested_container_reservation_is_unknown_until_it_left_the_window() -> None:
    """l-tests-r3: it is there from 20 s to 50 s, and nothing in the tree is a client."""
    fake = Fake([_tree(0, 201)])
    fake.ends = 200.0
    outer, boxed = a_hold(ID), a_hold(BOXED, ID, container=True)
    fake.holds = lambda: (outer, boxed) if 20 <= fake.now < 50 else (outer,)
    fake.readings = [_tree(0, 201)] * 20 + [{}]
    fake.watch().run()
    states = [use.state for use, _ in fake.records]
    assert states[:2] == ["measuring"] * 2  # at 0 and 10 s
    assert states[2:11] == ["unknown"] * 9  # the time to 50 s is marked; at 110 s it is gone
    assert states[11] == "within"
    assert all(BOXED in use.reason for use, _ in fake.records[2:11])


def test_the_reservation_gone_or_its_lock_file_missing_ends_it() -> None:
    """l-tests-r4: on a real ledger."""
    cap, grant = held(1)
    fake = Fake([_tree(0, 201)])
    fake.holds = read = _holds(ledger_dir(), grant.hold.id)
    got = read()
    assert not isinstance(got, (str, Unread)) and [h.id for h in got] == [grant.hold.id]
    ledger = ledger_dir() / "compute.json"
    text = ledger.read_text()
    ledger.write_text("{")
    broken = read()
    assert isinstance(broken, Unread) and "the CPU ledger cannot be read" in broken.reason
    lock = ledger_dir() / "compute" / f"{grant.hold.id}.lock"
    lock.rename(lock.with_suffix(".away"))
    assert fake.watch().run() == "no lock file"
    ledger.write_text(text)
    assert fake.watch().run() == "no lock file"
    lock.with_suffix(".away").rename(lock)
    cap.end(grant)
    assert fake.watch().run() == "gone"


def test_three_failed_readings_in_a_row_after_the_command_ended_end_it() -> None:
    """l-errors-r5: `ps` is refused from some moment on. While the command runs it goes on."""
    no = Unread(reason="ps did not answer")
    fake = Fake([_tree(0, 201), *[no] * 7, _tree(0, 201), no])
    fake.ends = 55.0
    assert fake.watch().run() == "nothing readable"
    # 0 s, failed 10-50 s, failed at the end and once more, one that worked, three that failed
    assert len(fake.taken) == 12
    # l-errors-r6: why it ended is what is told of it then
    assert fake.records[-1][0] == Use("unknown", f"{FAILED}: ps did not answer")


def test_an_unreadable_ledger_is_unknown_and_it_ends_with_its_tree() -> None:
    fake = Fake([_tree(0, 201), _tree(0, 201), _tree(0, 201), {}])
    fake.holds = lambda: Unread(reason="the CPU ledger cannot be read: not JSON")
    fake.ends = 25.0
    assert fake.watch().run() == "nothing left"
    states = [use for use, _ in fake.records]
    assert states[1].state == "unknown" and "ledger" in states[1].reason


def test_a_failed_reading_is_unknown() -> None:
    fake = Fake([_tree(0, 201), Unread(reason="ps did not answer"), {}])
    fake.ends = 15.0
    fake.watch().run()
    assert fake.records[1][0] == Use("unknown", "ps did not answer; measuring again")


def test_slow_readings_never_take_more_than_a_twentieth_of_its_time() -> None:
    fake = Fake([{}], cost=2.0)  # 2 s a reading: at least 40 s apart
    busy = Busy(fake, 0.1)
    fake.read = busy  # type: ignore[method-assign]
    fake.ends = 1000.0
    fake.watch().run()
    assert fake.spent / fake.now <= 1 / 20 + 0.01
    assert all(interval >= 40 for _, interval in fake.records[:-2])


def test_a_container_client_in_the_tree_is_unknown() -> None:
    fake = Fake([{}])
    procs = _tree(0, 201)
    procs[202] = Proc(202, ROOT, 0.0, 0.0, "docker")
    fake.readings = [procs] * 8 + [{}]
    fake.ends = 75.0
    fake.watch().run()
    assert any("docker" in use.reason for use, _ in fake.records)


# -- real processes -----------------------------------------------------------------------------


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    config = tmp_path / "config"
    (config / "fr").mkdir(parents=True)
    (config / "fr" / "compute.yaml").write_text("schema_version: 1\nbudget: 9\nper_command: 5\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.chdir(tmp_path)
    return dict(os.environ)


def _fr(*args: str) -> list[str]:
    return [PY, "-m", "fr", "hosts", "run", *args]


def _run(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(_fr(*args), env=env, capture_output=True, text=True, timeout=60)


def _py(code: str) -> tuple[str, ...]:
    return (PY, "-c", code)


_OWN_USE_LOCK = (
    "import os\n"
    "from pathlib import Path\n"
    "from fr.capacity.alive import lock_state\n"
    "hold = os.environ['FR_COMPUTE_HOLD'].split(',')[-1]\n"
    "locks = Path(os.environ['FR_HOST_CACHE_DIR']) / 'compute'\n"
    "print(hold, lock_state(locks / f'{hold}.use.lock') == 'held')\n"
)


def test_the_helper_is_ready_before_the_command_starts(env: dict[str, str]) -> None:
    done = _run(env, "--", *_py(_OWN_USE_LOCK))
    assert done.returncode == 0, done.stderr
    hold, state = done.stdout.split()
    assert state == "True"
    assert lock_state(ledger_dir() / "compute" / f"{hold}.lock") == "free"  # never its lock


def test_no_helper_for_a_container_command(env: dict[str, str]) -> None:
    done = _run(env, "--container", "--", *_py(_OWN_USE_LOCK))
    assert done.returncode == 0, done.stderr
    assert done.stdout.split()[1] == "False"
    assert list((ledger_dir() / "compute").glob("*.use.*")) == []


def test_no_second_helper_inside_a_measured_reservation(env: dict[str, str]) -> None:
    done = _run(env, "--cpus", "2", "--", *_fr("--", *_py(_OWN_USE_LOCK)))
    assert done.returncode == 0, done.stderr
    inner, state = done.stdout.split()
    assert state == "False"
    assert not (ledger_dir() / "compute" / f"{inner}.use.json").exists()


def test_the_command_has_no_extra_child_and_no_descriptor_of_frs_but_the_lock(
    env: dict[str, str],
) -> None:
    code = (
        "import os\n"
        "try:\n    os.waitpid(-1, os.WNOHANG); print('a child')\n"
        "except ChildProcessError:\n    print('no child')\n"
        "fds = sorted(int(f) for f in os.listdir('/dev/fd'))\n"
        "print(len([f for f in fds if f > 2]))\n"
    )
    done = _run(env, "--", *_py(code))
    assert done.returncode == 0, done.stderr
    child, extra = done.stdout.split("\n")[:2]
    assert child == "no child"
    assert int(extra) == 2  # the lock, and the listing's own descriptor


@contextlib.contextmanager
def _measured(env: dict[str, str]) -> Iterator[subprocess.Popen[str]]:
    """A command that runs until the end of the block, its helper ready."""
    proc = subprocess.Popen(
        _fr("--", *_py("import sys; sys.stdin.readline()")),
        env={**env, "FR_COMPUTE_WAIT": "30"},
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        # its lock is taken after the first process forked and ended: only the helper is left
        _until_held(ledger_dir() / "compute", seconds=30)
        yield proc
    finally:
        assert proc.stdin is not None
        proc.stdin.close()
        proc.wait(30)


def test_the_helper_carries_no_variable_of_fr_and_the_id_nowhere(env: dict[str, str]) -> None:
    """l-security-r2: every user of the host can read its arguments."""
    with _measured(env) as proc:
        pids = _helpers(proc.pid, seconds=20)
        (hold,) = json.loads((ledger_dir() / "compute.json").read_text())["holds"]
        assert pids
        for pid in pids:
            seen = _env_and_args(pid)
            assert "fr.capacity.watch" in seen
            assert "FR_COMPUTE_" not in seen and hold["id"] not in seen


def test_the_helper_is_in_a_session_of_its_own(env: dict[str, str]) -> None:
    """l-tests-r6: so a Ctrl-C that the command handles does not end its measure."""
    with _measured(env) as proc:
        (helper,) = _helpers(proc.pid, seconds=20)
        assert os.getsid(helper) != os.getsid(proc.pid)
        assert os.getpgid(helper) != os.getpgid(proc.pid)


def _held(locks: Path) -> bool:
    return any(lock_state(p) == "held" for p in locks.glob("*.use.lock"))


def _until_held(locks: Path, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while not _held(locks):
        if time.monotonic() > deadline:
            raise AssertionError(f"no helper holds its lock within {seconds:g} s")
        time.sleep(0.05)


def _helpers(pid: int, seconds: float) -> list[int]:
    """The helpers that watch *pid*, by their arguments."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        out = subprocess.run(
            ["ps", "-axww", "-o", "pid=,command="],
            capture_output=True,
            text=True,
            errors="replace",  # the arguments of any process of the host
            check=True,
        ).stdout
        found = [
            int(line.split()[0])
            for line in out.splitlines()
            if "fr.capacity.watch" in line and f" {pid} " in line
        ]
        if found:
            return found
        time.sleep(0.1)
    return []


def _env_and_args(pid: int) -> str:
    if sys.platform.startswith("linux"):
        base = Path(f"/proc/{pid}")
        return ((base / "environ").read_bytes() + (base / "cmdline").read_bytes()).decode()
    return subprocess.run(
        ["ps", "-Eww", "-o", "command=", "-p", str(pid)], capture_output=True, text=True
    ).stdout


def test_a_piped_command_ends_with_it_while_what_it_left_behind_lives(
    env: dict[str, str], tmp_path: Path
) -> None:
    pid_file = tmp_path / "left.pid"
    code = f"sleep 30 </dev/null >/dev/null 2>&1 & echo $! > {pid_file}; echo done"
    started = time.monotonic()
    done = subprocess.run(
        ["/bin/sh", "-c", '"$@" 2>&1 | cat', "sh", *_fr("--", "sh", "-c", code)],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    took = time.monotonic() - started
    left = int(pid_file.read_text())
    try:
        assert done.returncode == 0 and "done" in done.stdout, done.stderr
        assert took < 10
        os.kill(left, 0)  # still there, and measured
        assert _held(ledger_dir() / "compute")
    finally:
        os.kill(left, signal.SIGKILL)


def test_an_exec_that_fails_ends_the_helper_and_frees_the_cpus(
    env: dict[str, str], tmp_path: Path
) -> None:
    plain = tmp_path / "noshebang"
    plain.write_bytes(b"\x00\x01 not a program\n")
    plain.chmod(0o755)
    done = _run(env, "--", str(plain))
    assert done.returncode == 126, done.stderr
    ledger = json.loads((ledger_dir() / "compute.json").read_text())
    assert ledger["holds"] == []
    no_helper_left(ledger_dir())
    assert list((ledger_dir() / "compute").glob("*.use.*")) == []  # the hold is gone


def test_the_window_of_fr_compute_overuse_seconds_reaches_the_helper(env: dict[str, str]) -> None:
    """The first reading records the interval: a sixth of the window, 10 s without the variable,
    or twenty times what a reading took."""
    with _measured({**env, "FR_COMPUTE_OVERUSE_SECONDS": "6"}):
        deadline = time.monotonic() + 30
        while not (used := list((ledger_dir() / "compute").glob("*.use.json"))):
            assert time.monotonic() < deadline, "no reading was recorded within 30 s"
            time.sleep(0.05)
        assert json.loads(used[0].read_text())["interval"] != 10


_FAILING_READING = """
import fr.capacity.cpu_time as cpu_time


def fails(*args, **kwargs):
    raise RuntimeError("SECRET")


cpu_time.read_tree = fails
"""


def test_a_helper_that_fails_later_records_the_type_of_the_failure_only(
    env: dict[str, str], tmp_path: Path
) -> None:
    """l-errors-r2."""
    done = _run(_with_site(env, tmp_path, _FAILING_READING), "--", "true")
    assert done.returncode == 0 and "not measured" not in done.stderr, done.stderr
    no_helper_left(ledger_dir())
    locks = ledger_dir() / "compute"
    (used,) = locks.glob("*.use.json")
    got = read_use(locks, used.name.removesuffix(".use.json"), datetime.now(UTC))
    assert got == Use("unknown", "the helper that measured it failed: RuntimeError")
    assert "SECRET" not in used.read_text()


# -- the handshake ------------------------------------------------------------------------------


def _fake_python(tmp_path: Path, body: str) -> Path:
    fake = tmp_path / "python"
    fake.write_text(f"#!/bin/sh\n{body}\n")
    fake.chmod(0o755)
    return fake


def test_a_first_process_not_done_in_time_is_ended_and_gone_on_without(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r2: on a loaded host it is still importing."""
    pid_file = tmp_path / "late.pid"
    fake = _fake_python(tmp_path, f"echo $$ > {pid_file}\nexec sleep 30")
    monkeypatch.setattr(sys, "executable", str(fake))
    monkeypatch.setattr(watch_mod, "READY_WAIT", 1.0)
    started = time.monotonic()
    assert start(tmp_path, ID, 1, "x", 5, 60) == "its helper was not ready within 1 s"
    assert time.monotonic() - started < 10
    if pid_file.exists():  # a loaded host may not even have started it
        with pytest.raises(ProcessLookupError):
            os.kill(int(pid_file.read_text()), 0)


_BROKEN_HELPER = """
import sys
from fr.cli import app
from fr.commands import hosts_run_cmd

real, python = hosts_run_cmd.start, sys.executable


def start(*args):
    sys.executable = {python!r}
    try:
        return real(*args)
    finally:
        sys.executable = python


hosts_run_cmd.start = start
app(sys.argv[1:])
"""


@pytest.mark.parametrize(
    ("python", "why"),
    [
        ("fails", "its helper ended before it was ready"),
        ("missing", "its helper cannot be started: No such file or directory"),
    ],
)
def test_a_helper_that_does_not_start_is_told_and_the_command_runs_all_the_same(
    env: dict[str, str], tmp_path: Path, python: str, why: str
) -> None:
    """l-tests-r2, l-errors-r2."""
    fake = _fake_python(tmp_path, "exit 1") if python == "fails" else tmp_path / "missing"
    fr = tmp_path / "broken_fr.py"
    fr.write_text(_BROKEN_HELPER.format(python=str(fake)))
    done = subprocess.run(
        [PY, str(fr), "hosts", "run", "--", *_py("print('ran'); raise SystemExit(3)")],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert (done.returncode, done.stdout) == (3, "ran\n"), done.stderr
    told = [line for line in done.stderr.splitlines() if "measured" in line]
    assert told == [f"fr hosts run: its CPU use is not measured: {why}"]


_MANY_DESCRIPTORS = """
import os, resource, sys
from pathlib import Path
from fr.capacity import watch
from fr.capacity.ledger import ledger_dir
resource.setrlimit(resource.RLIMIT_NOFILE, (2048, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))
while os.dup(0) < 1100:
    pass
(ledger_dir() / "compute").mkdir(parents=True, mode=0o700)
print(watch.start(ledger_dir(), sys.argv[1], 1, "x", 5, 60))
"""


def test_the_helper_starts_from_a_process_with_over_1024_descriptors() -> None:
    """l-errors-r4: `select` refuses such a descriptor."""
    done = subprocess.run(
        [PY, "-c", _MANY_DESCRIPTORS, ID], capture_output=True, text=True, timeout=30
    )
    assert done.stdout.strip() == "None", done.stderr


def test_a_helper_not_ready_in_time_is_gone_on_without(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid_file = tmp_path / "late.pid"
    fake = _fake_python(tmp_path, f"(sleep 30 & echo $! > {pid_file}; wait) &\nexit 0")
    monkeypatch.setattr(sys, "executable", str(fake))
    monkeypatch.setattr(watch_mod, "READY_WAIT", 0.5)
    started = time.monotonic()
    try:
        assert start(tmp_path, ID, 1, "x", 5, 60) == "its helper was not ready within 0.5 s"
        assert time.monotonic() - started < 3
    finally:
        deadline = time.monotonic() + 10
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        os.kill(int(pid_file.read_text()), signal.SIGKILL)


def _helper_main(tmp_path: Path, pid: int, close_read: bool) -> tuple[bytes, Path]:
    """The real helper for *pid*, over a pipe, its stderr the file `said`; what it wrote to the
    pipe, and its lock file."""
    read, write = os.pipe()
    root = tmp_path / "host"
    (root / "compute").mkdir(parents=True, mode=0o700)
    if close_read:
        os.close(read)
    said = os.open(tmp_path / "said", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    argv = [str(root), str(pid), "1", "x", "5", "60", str(write), str(said)]
    env = {k: v for k, v in os.environ.items() if not k.startswith("FR_COMPUTE_")}
    child = subprocess.Popen(
        [PY, "-P", "-m", "fr.capacity.watch", *argv],
        stdin=subprocess.PIPE,
        pass_fds=(write, said),
        env=env,
        stderr=said,
    )
    os.close(write)
    os.close(said)
    child.communicate(ID.encode(), 30)
    got = b"unanswered"
    if not close_read:
        if select.select([read], [], [], 20)[0]:
            got = os.read(read, 512)
        os.close(read)
    return got, root / "compute" / f"{ID}.use.lock"


def test_a_helper_that_cannot_register_ends_and_says_why(tmp_path: Path) -> None:
    gone = subprocess.Popen(["true"])
    gone.wait()
    got, lock = _helper_main(tmp_path, gone.pid, close_read=False)
    assert got == b"its helper cannot watch for the command's end: No such process"
    assert not lock.exists() or lock_state(lock) == "free"
    assert (tmp_path / "said").read_text() == ""  # no traceback on the command's stderr


def test_nothing_the_helper_python_prints_reaches_the_commands_stderr(tmp_path: Path) -> None:
    fake = _fake_python(tmp_path, "echo 'Traceback (most recent call last):' >&2\nexit 1")
    code = (
        "import sys\nfrom pathlib import Path\nfrom fr.capacity import watch\n"
        f"sys.executable = {str(fake)!r}\n"
        f"print(watch.start(Path({str(tmp_path)!r}), {ID!r}, 1, 'x', 5, 60))\n"
    )
    done = subprocess.run([PY, "-c", code], capture_output=True, text=True, timeout=30)
    assert done.stdout.strip() == "its helper ended before it was ready" and done.stderr == ""


def test_the_end_is_seen_without_os_pidfd_open(monkeypatch: pytest.MonkeyPatch) -> None:
    if not sys.platform.startswith("linux"):
        pytest.skip("pidfd is Linux's")
    monkeypatch.delattr(os, "pidfd_open", raising=False)  # as on uv's own Python builds
    sleeper = subprocess.Popen(["sleep", "30"])
    try:
        waiting = threading.Thread(target=EndOf(sleeper.pid).wait, daemon=True)
        waiting.start()
        waiting.join(0.2)
        assert waiting.is_alive()
        sleeper.kill()
        waiting.join(10)  # seen before its parent collects it
        assert not waiting.is_alive()
        sleeper.wait()
    finally:
        sleeper.kill()
        sleeper.wait()


def test_a_gone_process_cannot_be_registered() -> None:
    gone = subprocess.Popen(["true"])
    gone.wait()
    with pytest.raises(OSError):
        EndOf(gone.pid)


_SLOW_FIRST_READING = """
import time
import fr.capacity.cpu_time as cpu_time

real, calls = cpu_time.read_tree, []


def slow(*args, **kwargs):
    calls.append(1)
    if len(calls) == 1:
        time.sleep(25)
    return real(*args, **kwargs)


cpu_time.read_tree = slow
"""


def _with_site(env: dict[str, str], tmp_path: Path, code: str) -> dict[str, str]:
    """*env* in which every Python runs *code* as it starts."""
    site = tmp_path / "site"
    site.mkdir()
    (site / "sitecustomize.py").write_text(code)
    paths = [str(site), *filter(None, [env.get("PYTHONPATH")])]
    return {**env, "PYTHONPATH": os.pathsep.join(paths)}


def test_a_slow_reading_does_not_hold_a_piped_command(env: dict[str, str], tmp_path: Path) -> None:
    env = _with_site(env, tmp_path, _SLOW_FIRST_READING)
    started = time.monotonic()
    done = subprocess.run(
        ["/bin/sh", "-c", '"$@" 2>&1 | cat', "sh", *_fr("--", "true")],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    took = time.monotonic() - started
    assert done.returncode == 0, done.stdout
    assert "granted 1 of 9" in done.stdout
    assert took < 15, f"the pipe was held {took:.1f} s, by a reading of 25 s"


def test_a_helper_that_finds_the_pipe_closed_ends_at_once(tmp_path: Path) -> None:
    sleeper = subprocess.Popen(["sleep", "30"])
    try:
        _, lock = _helper_main(tmp_path, sleeper.pid, close_read=True)
        deadline = time.monotonic() + 20
        while lock.exists() and lock_state(lock) == "held" and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not lock.exists()
    finally:
        sleeper.kill()
        sleeper.wait()


# -- stderr -------------------------------------------------------------------------------------

_SAY = """
import fcntl, os, select, sys, threading, time
from fr.capacity import watch
before = fcntl.fcntl(2, fcntl.F_GETFL)
file = sys.argv[1] == "file"
ended = threading.Event()
if sys.argv[1] == "ended":
    ended.set()
if sys.argv[1] == "room":  # poll says there is room, as it may for a pipe with a little

    class Room:
        def register(self, fd, events):
            self.fd = fd

        def poll(self, timeout):
            return [(self.fd, select.POLLOUT)]

    watch.select.poll = Room
if file:
    os.write(2, b"abc")
started = time.monotonic()
wrote = watch.say("fr hosts run: a line\\n", 2, ended)
took = time.monotonic() - started
if file:
    os.write(2, b"def")
print(took, fcntl.fcntl(2, fcntl.F_GETFL) == before, wrote)
"""


def _say(stderr: int, kind: str) -> tuple[float, bool, bool]:
    done = subprocess.run(
        [PY, "-c", _SAY, kind], stderr=stderr, stdout=subprocess.PIPE, text=True, timeout=10
    )
    assert done.returncode == 0
    took, same, wrote = done.stdout.split()
    return float(took), same == "True", wrote == "True"


def test_a_write_that_blocks_after_poll_said_there_was_room_ends_within_a_second() -> None:
    """p2-r9: the timer, not poll, bounds the write."""
    read, write = os.pipe()
    flags = fcntl.fcntl(write, fcntl.F_GETFL)
    fcntl.fcntl(write, fcntl.F_SETFL, flags | os.O_NONBLOCK)
    with contextlib.suppress(BlockingIOError):
        while True:
            os.write(write, b"x" * 4096)
    fcntl.fcntl(write, fcntl.F_SETFL, flags)  # blocking again, and full
    try:
        took, same, wrote = _say(write, "room")
        assert took < 1.5 and same and not wrote
    finally:
        os.close(read)
        os.close(write)


def test_a_full_pipe_drops_the_line_within_a_second_and_its_flags_stay() -> None:
    read, write = os.pipe()
    flags = fcntl.fcntl(write, fcntl.F_GETFL)
    fcntl.fcntl(write, fcntl.F_SETFL, flags | os.O_NONBLOCK)
    try:
        while True:
            os.write(write, b"x" * 4096)
    except BlockingIOError:
        pass
    fcntl.fcntl(write, fcntl.F_SETFL, flags)
    try:
        took, same, wrote = _say(write, "pipe")
        assert took < 1.5 and same and not wrote
    finally:
        os.close(read)
        os.close(write)


def test_a_closed_pipe_harms_nobody() -> None:
    read, write = os.pipe()
    os.close(read)
    try:
        took, same, wrote = _say(write, "pipe")
        assert took < 1.5 and same and not wrote
    finally:
        os.close(write)


def test_a_file_gets_the_line_at_its_end(tmp_path: Path) -> None:
    path = tmp_path / "err"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        assert _say(fd, "file")[2] is True
    finally:
        os.close(fd)
    assert path.read_text() == "abcfr hosts run: a line\ndef"


def test_no_line_is_written_after_the_end(tmp_path: Path) -> None:
    path = tmp_path / "err"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        assert _say(fd, "ended")[2] is False
    finally:
        os.close(fd)
    assert path.read_text() == ""
