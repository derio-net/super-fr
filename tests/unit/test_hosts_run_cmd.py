"""`fr hosts run` with real child processes (spec 2026-12-batch-compute-admission R3, R4, R10).

Each case runs `python -m fr hosts run` in a child: the command replaces that process, so it
could never run inside the test's own. The ledger and `compute.yaml` are the test's own
(budget 9, one command at most 5)."""

from __future__ import annotations

import contextlib
import json
import os
import re
import select
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import IO

import pytest
from fr.capacity.alive import lock_state, read_processes
from fr.capacity.compute_config import Budget
from fr.capacity.host_compute import FileHostCompute
from fr.capacity.ledger import ledger_dir
from fr.capacity.model import ComputeAsk, Unread
from fr.commands.hosts_run_cmd import FORWARDED

PY = sys.executable


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    config = tmp_path / "config"
    (config / "fr").mkdir(parents=True)
    (config / "fr" / "compute.yaml").write_text("schema_version: 1\nbudget: 9\nper_command: 5\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    # a stand-in pytest that prints the line it was given and the variables
    (bin_dir / "pytest").write_text(
        f"#!{PY}\nimport os, sys\nprint(' '.join(sys.argv[1:]))\n"
        "env = os.environ\n"
        "print(env.get('FR_COMPUTE_CPUS'), env.get('PYTEST_XDIST_AUTO_NUM_WORKERS'))\n"
    )
    (bin_dir / "pytest").chmod(0o755)
    (bin_dir / "docker").write_text("#!/bin/sh\necho 4 8589934592\n")
    (bin_dir / "docker").chmod(0o755)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.chdir(tmp_path)
    return dict(os.environ)


def _fr(*args: str) -> list[str]:
    return [PY, "-m", "fr", "hosts", "run", *args]


def _run(env: dict[str, str], *args: str, **kw: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        _fr(*args),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        **kw,  # type: ignore[call-overload]
    )


def _until(condition: Callable[[], bool], what: str, seconds: float = 30.0) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"not within {seconds:g} s: {what}")
        time.sleep(0.05)


def _ledger() -> dict:  # type: ignore[type-arg]
    path = ledger_dir() / "compute.json"
    return json.loads(path.read_text()) if path.exists() else {"holds": [], "waiters": []}


def _holds() -> list[str]:
    return [h["id"] for h in _ledger()["holds"]]


_PATCHED = """
import os, signal, subprocess, sys
from fr.capacity.ledger import ledger_dir
from fr.cli import app
from fr.commands import hosts_run_cmd as cmd

signal.signal(signal.SIGINT, signal.default_int_handler)  # a test run in the background ignores it
{patch}
app(["hosts", "run", *sys.argv[1:]])
"""
_AFTER_THE_GRANT = """
real = cmd.fit

def after_the_grant(*args):
    {act}
    return real(*args)

cmd.fit = after_the_grant
"""


def _run_patched(env: dict[str, str], patch: str, *args: str) -> subprocess.CompletedProcess[str]:
    """`fr hosts run` in a child of its own whose module *patch* changed first."""
    code = _PATCHED.format(patch=patch)
    return subprocess.run(
        [PY, "-c", code, *args], env=env, capture_output=True, text=True, timeout=60
    )


# -- it becomes the command ---------------------------------------------------------------------


def test_the_command_is_the_process_that_ran_fr_with_its_streams_status_and_directory(
    env: dict[str, str], tmp_path: Path
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    code = (
        "import os, sys; print(os.getpid()); print(os.getcwd()); "
        "sys.stdout.write(sys.stdin.read()); sys.exit(7)"
    )
    proc = subprocess.Popen(
        _fr("--", PY, "-c", code),
        env=env,
        cwd=work,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    out, err = proc.communicate("through\n", timeout=60)
    assert proc.returncode == 7, err
    pid, cwd, passed = out.splitlines()
    assert int(pid) == proc.pid
    assert Path(cwd).resolve() == work.resolve()
    assert passed == "through"
    assert "granted 1" in err


def test_sigpipe_and_sigxfsz_are_at_their_defaults_in_the_command(env: dict[str, str]) -> None:
    done = _run(env, "--", "bash", "-c", "trap -p")
    assert done.returncode == 0, done.stderr
    assert "SIGPIPE" not in done.stdout and "SIGXFSZ" not in done.stdout


def test_a_signal_death_is_the_commands_own(env: dict[str, str]) -> None:
    done = _run(env, "--", "sh", "-c", "kill -TERM $$")
    assert done.returncode == -signal.SIGTERM


def test_stderr_names_what_was_asked_granted_and_lowered(env: dict[str, str]) -> None:
    done = _run(env, "--", "pytest", "-n", "8", "-q")
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["-n 5 -q", "5 5"]
    assert "asked 8" in done.stderr and "granted 5" in done.stderr
    assert "-n 8 -> -n 5" in done.stderr


def test_the_command_carries_the_id_and_holds_the_lock_while_it_runs(env: dict[str, str]) -> None:
    proc = subprocess.Popen(
        _fr(
            "--cpus",
            "2",
            "--",
            PY,
            "-c",
            "import os, time; print(os.environ['FR_COMPUTE_HOLD'], flush=True); time.sleep(30)",
        ),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        hold = proc.stdout.readline().strip()
        assert hold in _holds()
        assert lock_state(ledger_dir() / "compute" / f"{hold}.lock") == "held"
    finally:
        proc.kill()
        proc.wait(30)


# -- what runs nothing --------------------------------------------------------------------------


def test_a_command_not_found_is_127_and_one_not_executable_126(
    env: dict[str, str], tmp_path: Path
) -> None:
    assert _run(env, "--", "no-such-program-fr").returncode == 127
    plain = tmp_path / "plain.sh"
    plain.write_text("#!/bin/sh\necho ran\n")
    done = _run(env, "--", str(plain))
    assert done.returncode == 126 and "ran" not in done.stdout
    assert _holds() == []


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("--",),
        ("--cpus", "0", "--", "touch", "ran"),
        ("--cpus", "5-2", "--", "touch", "ran"),
        ("--cpus", "x", "--", "touch", "ran"),
        ("--cpus", "6", "--", "touch", "ran"),  # refused: above the share, and it cannot be lowered
        ("--wait", "-1", "--", "touch", "ran"),
        ("--wait", "nan", "--", "touch", "ran"),
        ("--wait", "inf", "--", "touch", "ran"),
    ],
)
def test_a_wrong_request_exits_2_having_run_nothing(
    env: dict[str, str], tmp_path: Path, args: tuple[str, ...]
) -> None:
    done = _run(env, *args)
    assert done.returncode == 2, (done.stdout, done.stderr)
    assert done.stderr.strip() and "Traceback" not in done.stderr
    assert not (tmp_path / "ran").exists()


def _keeper(cpus: int) -> tuple[FileHostCompute, int]:
    cap = FileHostCompute(
        ledger_dir(),
        budget=lambda: Budget(9, 5, "t", "t", Path("/c")),
        container=lambda: Unread(reason="none"),
        memory=lambda: 0.6,
        processes=read_processes,
        clock=lambda: datetime.now(UTC),
        sleep=time.sleep,
    )
    ask = ComputeAsk(
        id=f"cpu-{os.getpid():016x}",
        command="keeper",
        directory="/",
        key="keeper",
        asked=cpus,
        lowerable=False,
    )
    got = cap.claim(ask, wait=0, report=lambda s: None)
    assert got.grant is not None
    return cap, got.grant.fd


def test_a_wait_that_runs_out_exits_75_having_run_nothing(
    env: dict[str, str], tmp_path: Path
) -> None:
    _, fd = _keeper(5)
    try:
        done = _run(env, "--wait", "0", "--cpus", "5", "--", "touch", "ran")
        assert done.returncode == 75, done.stderr
        assert "waited 0 s" in done.stderr  # the reason depends on the host's memory
        assert not (tmp_path / "ran").exists()
    finally:
        os.close(fd)


def test_fr_compute_wait_bounds_the_wait(env: dict[str, str]) -> None:
    _, fd = _keeper(5)
    try:
        done = _run({**env, "FR_COMPUTE_WAIT": "0"}, "--cpus", "5", "--", "true")
        assert done.returncode == 75
    finally:
        os.close(fd)


def _waiting(env: dict[str, str], fr: list[str] | None = None) -> subprocess.Popen[str]:
    """An `fr hosts run`, started as *fr*, that waits behind the 5 CPUs of a keeper."""
    proc = subprocess.Popen(
        [*(fr or _fr()), "--cpus", "5", "--", "touch", "ran"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),  # noqa: PLW1509
    )
    assert proc.stderr is not None and "waiting: " in proc.stderr.readline()
    return proc


def test_ctrl_c_while_it_waits_says_that_nothing_ran_and_exits_130(
    env: dict[str, str], tmp_path: Path
) -> None:
    """l-docs-accuracy-r9: 130 alone would read as the command's own."""
    _, fd = _keeper(5)
    proc = _waiting(env)
    try:
        proc.send_signal(signal.SIGINT)
        _, err = proc.communicate(timeout=60)
    finally:
        os.close(fd)
    assert proc.returncode == 130 and "nothing ran" in err and "Traceback" not in err, err
    assert not (tmp_path / "ran").exists()
    assert _ledger()["waiters"] == [] and _ledger()["left"] == []


_DURING = """
from fr.capacity.host_compute import FileHostCompute
real_{name} = FileHostCompute.{name}

def {name}(*args, **kw):
    os.kill(os.getpid(), {number})
    return real_{name}(*args, **kw)

FileHostCompute.{name} = {name}
"""


@pytest.mark.parametrize("second", [signal.SIGINT, signal.SIGTERM])
def test_a_second_signal_does_not_cut_short_the_way_out_of_the_queue(
    env: dict[str, str], tmp_path: Path, second: int
) -> None:
    """l-errors-r10: it left the waiter and its lock file."""
    _, fd = _keeper(5)
    code = _PATCHED.format(patch=_DURING.format(name="_abandon", number=int(second)))
    proc = _waiting(env, [PY, "-c", code])
    try:
        proc.send_signal(signal.SIGINT)
        _, err = proc.communicate(timeout=60)
    finally:
        os.close(fd)
    assert proc.returncode == 130 and "Traceback" not in err, err
    assert not (tmp_path / "ran").exists()
    assert _ledger()["waiters"] == [] and _ledger()["left"] == []


@pytest.mark.parametrize("first", ["os.kill(os.getpid(), signal.SIGINT)", "raise OSError('x')"])
def test_a_signal_while_the_grant_is_given_back_leaves_no_reservation(
    env: dict[str, str], tmp_path: Path, first: str
) -> None:
    during = _DURING.format(name="returned", number=int(signal.SIGTERM))
    patch = _AFTER_THE_GRANT.format(act=first) + during
    done = _run_patched(env, patch, "--container", "--", "touch", "ran")
    assert done.returncode in (2, 130) and "Traceback" not in done.stderr, done.stderr
    assert _holds() == [] and not (tmp_path / "ran").exists()


def test_a_waiter_that_is_ended_dies_of_the_signal_and_keeps_its_place(
    env: dict[str, str], tmp_path: Path
) -> None:
    _, fd = _keeper(5)
    proc = _waiting(env)
    try:
        proc.send_signal(signal.SIGTERM)
        _, err = proc.communicate(timeout=60)
    finally:
        os.close(fd)
    assert proc.returncode == -signal.SIGTERM and "nothing ran" in err, err
    assert not (tmp_path / "ran").exists()
    assert _ledger()["waiters"] == [] and len(_ledger()["left"]) == 1


# -- what is given up after the grant (l-errors-r2, l-errors-r6) ----------------------------------

BOTH = pytest.mark.parametrize("form", [(), ("--container",)], ids=["exec", "container"])


@BOTH
def test_a_closed_stderr_runs_nothing_and_leaves_no_reservation(
    env: dict[str, str], tmp_path: Path, form: tuple[str, ...]
) -> None:
    read, write = os.pipe()
    os.close(read)
    try:
        done = subprocess.run(
            _fr("--cpus", "4", *form, "--", "touch", "ran"),
            env=env,
            stdout=subprocess.PIPE,
            stderr=write,
            timeout=60,
        )
    finally:
        os.close(write)
    assert done.returncode == 2
    assert _holds() == [] and not (tmp_path / "ran").exists()


@BOTH
@pytest.mark.parametrize(
    ("number", "status"),
    [(signal.SIGINT, 130), (signal.SIGTERM, -signal.SIGTERM), (signal.SIGHUP, -signal.SIGHUP)],
)
def test_a_signal_between_the_grant_and_the_start_leaves_no_reservation(
    env: dict[str, str], tmp_path: Path, form: tuple[str, ...], number: int, status: int
) -> None:
    act = f"os.kill(os.getpid(), {int(number)})"
    done = _run_patched(env, _AFTER_THE_GRANT.format(act=act), *form, "--", "touch", "ran")
    assert done.returncode == status, done.stderr
    assert "nothing ran" in done.stderr and "Traceback" not in done.stderr
    assert _holds() == [] and not (tmp_path / "ran").exists()


@BOTH
@pytest.mark.parametrize("spoiled", [False, True])
def test_a_program_the_system_refuses_is_126_and_freed_whatever_the_ledger_says(
    env: dict[str, str], tmp_path: Path, form: tuple[str, ...], spoiled: bool
) -> None:
    plain = tmp_path / "noshebang"
    plain.write_bytes(b"\x00\x01 not a program\n")
    plain.chmod(0o755)
    act = "(ledger_dir() / 'compute.json').write_text('not json')" if spoiled else "pass"
    done = _run_patched(env, _AFTER_THE_GRANT.format(act=act), *form, "--", str(plain))
    assert done.returncode == 126, done.stderr
    assert "Exec format error" in done.stderr and "Traceback" not in done.stderr
    if spoiled:
        assert "compute.json" in done.stderr
    else:
        assert _holds() == []


# -- what fr is handed (l-errors-r8) --------------------------------------------------------------


def test_an_argument_that_is_not_utf_8_reaches_the_command(env: dict[str, str]) -> None:
    done = subprocess.run(
        [*map(os.fsencode, _fr("--")), b"printf", b"%s", b"\xff"],
        env=env,
        capture_output=True,
        timeout=60,
    )
    assert (done.returncode, done.stdout) == (0, b"\xff"), done.stderr


def test_a_working_directory_that_is_gone_is_a_refusal(env: dict[str, str], tmp_path: Path) -> None:
    gone = tmp_path / "gone"
    gone.mkdir()
    done = subprocess.run(
        ["/bin/sh", "-c", 'rmdir "$0" && exec "$@"', str(gone), *_fr("--", "/bin/echo", "ran")],
        env=env,
        cwd=gone,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 2, done.stderr
    assert "working directory" in done.stderr and "Traceback" not in done.stderr
    assert done.stdout == ""


# -- --container --------------------------------------------------------------------------------


def test_a_container_command_exits_with_its_status_and_is_freed(env: dict[str, str]) -> None:
    done = _run(env, "--container", "--", "sh", "-c", "exit 3")
    assert done.returncode == 3, done.stderr
    assert _holds() == []


_SLEEPS = "import time; print('ready', flush=True); time.sleep(30)"


@contextlib.contextmanager
def _contained(env: dict[str, str], code: str = _SLEEPS) -> Iterator[subprocess.Popen[str]]:
    """A `--container` command that said "ready", in a session with no terminal and with every
    signal at its default, ended with all it started."""
    proc = subprocess.Popen(
        _fr("--container", "--", PY, "-c", code),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
        preexec_fn=lambda: [signal.signal(n, signal.SIG_DFL) for n in FORWARDED],  # noqa: PLW1509
    )
    try:
        assert proc.stdout is not None and proc.stdout.readline().strip() == "ready"
        yield proc
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(30)


@pytest.mark.parametrize("number", FORWARDED)
def test_a_container_command_is_passed_each_signal_and_fr_exits_128_plus_n(
    env: dict[str, str], number: signal.Signals
) -> None:
    """l-tests-r1: sent to fr alone, so only fr can pass it on."""
    with _contained(
        env, f"import signal; signal.signal({int(number)}, signal.SIG_DFL); {_SLEEPS}"
    ) as proc:
        assert len(_holds()) == 1
        proc.send_signal(number)
        assert proc.wait(30) == 128 + number
        assert _holds() == []


def test_a_container_command_is_one_in_the_ledger_and_holds_the_lock_itself(
    env: dict[str, str],
) -> None:
    """l-tests-r2: killing fr alone frees nothing while the command runs."""
    with _contained(env) as proc:
        (hold,) = _ledger()["holds"]
        assert hold["container"] is True
        proc.kill()
        proc.wait(30)
        assert lock_state(ledger_dir() / "compute" / f"{hold['id']}.lock") == "held"


def test_the_container_runtimes_cpus_cap_a_container_command(env: dict[str, str]) -> None:
    """The stub docker has 4 CPUs, one command may have 5."""
    done = _run(env, "--container", "--", "pytest", "-n", "8")
    assert done.stdout.splitlines()[0] == "-n 4", done.stderr


# -- the --container parent (review p1-r9, p1-r14, p1-r15, p1-r16) -------------------------------


def test_a_container_command_that_cannot_start_is_126_and_freed(
    env: dict[str, str], tmp_path: Path
) -> None:
    plain = tmp_path / "noshebang"
    plain.write_bytes(b"\x00\x01 not a program\n")
    plain.chmod(0o755)
    done = _run(env, "--container", "--", str(plain))
    assert done.returncode == 126, done.stderr
    assert "Traceback" not in done.stderr
    assert _holds() == []


def test_a_ledger_error_on_return_keeps_the_commands_status(env: dict[str, str]) -> None:
    spoil = 'printf "not json" > "$FR_HOST_CACHE_DIR/compute.json"; exit 4'
    done = _run(env, "--container", "--", "sh", "-c", spoil)
    assert done.returncode == 4, done.stderr
    assert "compute.json" in done.stderr and "Traceback" not in done.stderr


def test_ctrl_c_reaches_a_container_command_once(env: dict[str, str]) -> None:
    import pty
    import select

    counter = (
        "import signal, sys, time\n"
        "n = [0]\n"
        "signal.signal(signal.SIGINT, lambda *a: n.__setitem__(0, n[0] + 1))\n"
        "print('ready', flush=True)\n"
        "end = time.monotonic() + 3\n"
        "while time.monotonic() < end: time.sleep(0.05)\n"
        "print('count', n[0], flush=True)\n"
    )
    pid, master = pty.fork()
    if pid == 0:  # the child leads a session whose terminal is the pty, in its foreground
        os.execve(PY, _fr("--container", "--", PY, "-c", counter), env)
    out = b""
    try:
        deadline = time.monotonic() + 30
        # `count N`, the command's last line: fr's own lines to the terminal say "count" too
        while not re.search(rb"count \d", out) and time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if not ready:
                continue
            try:
                chunk = os.read(master, 1024)
            except OSError:
                break
            if not chunk:
                break
            out += chunk
            if b"ready" in out and b"\x03" not in out:
                os.write(master, b"\x03")  # the terminal's Ctrl-C, to the foreground group
                out += b"\x03"
    finally:
        _, status = os.waitpid(pid, 0)
        os.close(master)
    assert b"count 1" in out, repr(out)


_EARLY = """
real = subprocess.Popen

def early(argv, **kw):  # a SIGTERM lands while the command is being started
    if argv[0] == "/bin/sleep":
        os.kill(os.getpid(), signal.SIGTERM)
    return real(argv, **kw)

subprocess.Popen = early
"""


def test_a_signal_while_the_container_command_starts_is_passed_on(env: dict[str, str]) -> None:
    done = _run_patched(env, _EARLY, "--container", "--", "/bin/sleep", "30")
    assert done.returncode == 128 + signal.SIGTERM, (done.returncode, done.stderr)
    assert _holds() == []


def test_a_signal_fr_inherited_as_ignored_stays_ignored_in_a_container_command(
    env: dict[str, str],
) -> None:
    """p1-r22: `nohup fr hosts run --container -- ...` survives a hang-up."""
    code = "import time; print('ready', flush=True); time.sleep(1.5); print('done', flush=True)"
    proc = subprocess.Popen(
        _fr("--container", "--", PY, "-c", code),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
        preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN),  # noqa: PLW1509
    )
    try:
        assert proc.stdout is not None and proc.stdout.readline().strip() == "ready"
        os.killpg(proc.pid, signal.SIGHUP)
        assert proc.wait(30) == 0
        assert proc.stdout.read().strip() == "done"
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(30)


_FG = """
import os, signal, sys, time
ready, argv = sys.argv[1], sys.argv[2:]
pid = os.fork()
if pid == 0:
    os.setpgid(0, 0)  # started in the background of this terminal
    os.execv(argv[0], argv)
end = time.monotonic() + 30
while not os.path.exists(ready) and time.monotonic() < end:
    time.sleep(0.05)
signal.signal(signal.SIGTTOU, signal.SIG_IGN)
os.tcsetpgrp(0, pid)  # `fg`
print("fg", flush=True)
os.waitpid(pid, 0)
"""


def test_ctrl_c_reaches_a_container_command_once_after_fg(
    env: dict[str, str], tmp_path: Path
) -> None:
    """p1-r26: whether fr is in the foreground is decided when the signal arrives."""
    import pty
    import select

    ready = tmp_path / "ready"
    counter = (
        "import signal, sys, time\n"
        "n = [0]\n"
        "signal.signal(signal.SIGINT, lambda *a: n.__setitem__(0, n[0] + 1))\n"
        f"open({str(ready)!r}, 'w').close()\n"
        "end = time.monotonic() + 4\n"
        "while time.monotonic() < end: time.sleep(0.05)\n"
        "print('count', n[0], flush=True)\n"
    )
    pid, master = pty.fork()
    if pid == 0:
        os.execve(
            PY, [PY, "-c", _FG, str(ready), *_fr("--container", "--", PY, "-c", counter)], env
        )
    out = b""
    try:
        deadline = time.monotonic() + 30
        # `count N`, the command's last line: fr's own lines to the terminal say "count" too
        while not re.search(rb"count \d", out) and time.monotonic() < deadline:
            if not select.select([master], [], [], 0.2)[0]:
                continue
            try:
                chunk = os.read(master, 1024)
            except OSError:
                break
            if not chunk:
                break
            out += chunk
            if b"fg" in out and b"\x03" not in out:
                time.sleep(0.2)
                os.write(master, b"\x03")
                out += b"\x03"
    finally:
        os.waitpid(pid, 0)
        os.close(master)
    assert b"count 1" in out, repr(out)


def test_wrapped_twice_the_inner_run_fits_its_own_command(
    env: dict[str, str], tmp_path: Path
) -> None:
    """p1-r29: the outer `fr hosts run` changes nothing behind an inner one, which lowers its
    own count and fills in its own `{cpus}` within the outer grant."""
    shim = tmp_path / "bin" / "fr"
    shim.write_text(f'#!/bin/sh\nexec {PY} -m fr "$@"\n')
    shim.chmod(0o755)
    done = _run(env, "--cpus", "2", "--", "fr", "hosts", "run", "--", "pytest", "-n", "4")
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines()[0] == "-n 2"
    done = _run(
        env, "--cpus", "2", "--", "fr", "hosts", "run", "--cpus", "4", "--", "echo", "{cpus}"
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "2"


def test_ctrl_c_reaches_a_container_command_once_with_every_stream_redirected(
    env: dict[str, str], tmp_path: Path
) -> None:
    """p1-r28: the foreground is the controlling terminal's, not the standard streams'."""
    import pty

    ready, count = tmp_path / "ready", tmp_path / "count"
    counter = (
        "import signal, time\n"
        "n = [0]\n"
        "signal.signal(signal.SIGINT, lambda *a: n.__setitem__(0, n[0] + 1))\n"
        f"open({str(ready)!r}, 'w').close()\n"
        "end = time.monotonic() + 3\n"
        "while time.monotonic() < end: time.sleep(0.05)\n"
        f"open({str(count)!r}, 'w').write(str(n[0]))\n"
    )
    pid, master = pty.fork()
    if pid == 0:
        keep = os.dup(0)  # the terminal stays open, on no standard stream
        os.set_inheritable(keep, True)
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(null, fd)
        os.execve(PY, _fr("--container", "--", PY, "-c", counter), env)
    try:
        deadline = time.monotonic() + 30
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        os.write(master, b"\x03")
        ended = 0
        while not ended and time.monotonic() < deadline:
            # macOS ends a session's leader only once its terminal's output (the ^C) is read
            if select.select([master], [], [], 0.05)[0]:
                with contextlib.suppress(OSError):
                    os.read(master, 1024)
            ended, _ = os.waitpid(pid, os.WNOHANG)
        if not ended:
            os.kill(pid, signal.SIGKILL)
    finally:
        os.close(master)
    assert ended, "fr did not end"
    assert count.read_text() == "1"


# -- a program whose workers fr does not read (spec 2027-01-batch-custom-compute-budget R1, R2) --


def _node(tmp_path: Path) -> list[str]:
    """A stand-in `node` that prints its arguments, runs until its input ends, and exits with
    NODE_EXIT; and `fr hosts run`, as the list returned and as `fr` on PATH, with the host's
    memory read as 60% free, so that the host's own memory never makes a case wait (p1-r7)."""
    node = tmp_path / "bin" / "node"
    node.write_text(
        f"#!{PY}\nimport os, sys\nprint(' '.join(sys.argv[1:]), flush=True)\n"
        "sys.stdin.read()\nsys.exit(int(os.environ.get('NODE_EXIT', '0')))\n"
    )
    node.chmod(0o755)
    steady = tmp_path / "steady_fr.py"
    steady.write_text(
        "import sys\nfrom fr.capacity import host_compute\n"
        "host_compute.read_memory = lambda: 0.6\n"
        "from fr.cli import app\napp(sys.argv[1:])\n"
    )
    shim = tmp_path / "bin" / "fr"
    shim.write_text(f'#!/bin/sh\nexec {PY} {steady} "$@"\n')
    shim.chmod(0o755)
    return [PY, str(steady), "hosts", "run", "--wait", "20"]


def _steady(fr: list[str], env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*fr, *args], env=env, input="", capture_output=True, text=True, timeout=60
    )


def _line(stream: IO[str] | None, seconds: float = 30.0) -> str:
    """The next line of *stream*, which must come within *seconds*."""
    assert stream is not None
    if not select.select([stream], [], [], seconds)[0]:
        raise AssertionError(f"no line within {seconds:g} s")
    return stream.readline()


def _lines(stderr: str) -> list[str]:
    return [ln for ln in stderr.splitlines() if ln.startswith("fr hosts run: ")]


def test_an_undeclared_program_is_told_after_the_grant_and_runs_as_it_is(
    env: dict[str, str], tmp_path: Path
) -> None:
    fr = _node(tmp_path)
    done = _steady(fr, {**env, "NODE_EXIT": "3"}, "--", "node", "sweep.cjs", "pages", "6")
    assert done.returncode == 3, done.stderr
    assert done.stdout == "sweep.cjs pages 6\n"
    grant, told = _lines(done.stderr)
    assert "asked 1, least 1: granted 1 of 9 CPUs" in grant
    assert told == (
        "fr hosts run: 1 CPU is reserved for node. If it works in parallel, stop it and "
        "declare that: `fr hosts run --cpus MIN-MAX -- …`, with `{cpus}` where it takes its "
        "worker count"
    )


def test_a_range_granted_in_part_without_cpus_on_the_line_is_told_and_runs(
    env: dict[str, str], tmp_path: Path
) -> None:
    fr = _node(tmp_path)
    done = _steady(fr, env, "--cpus", "1-6", "--", "node", "sweep.cjs", "pages", "6")
    assert done.returncode == 0, done.stderr
    assert done.stdout == "sweep.cjs pages 6\n"
    grant, told = _lines(done.stderr)
    assert "granted 5 of 9 CPUs" in grant
    assert told.startswith("fr hosts run: node was granted 5 of the 6 CPUs asked")


def test_a_declared_program_a_known_tool_and_an_inner_run_get_no_line(
    env: dict[str, str], tmp_path: Path
) -> None:
    fr = _node(tmp_path)
    for args in (
        ("--cpus", "1-6", "--", "node", "sweep.cjs", "pages", "{cpus}"),
        ("--cpus", "2", "--", "node", "sweep.cjs", "pages", "2"),
        ("--", "pytest", "-n", "2"),
    ):
        done = _steady(fr, env, *args)
        assert done.returncode == 0, done.stderr
        assert len(_lines(done.stderr)) == 1, done.stderr
    # one nested in a grant gets what is free there, and neither run prints the line
    done = _steady(
        fr,
        env,
        "--cpus",
        "3",
        "--",
        "fr",
        "hosts",
        "run",
        "--cpus",
        "1-6",
        "--",
        "node",
        "sweep.cjs",
        "pages",
        "{cpus}",
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == "sweep.cjs pages 3\n"
    assert "reserved for" not in done.stderr and "CPUs asked" not in done.stderr
    assert len(_lines(done.stderr)) == 2, done.stderr


def _sweep(fr: list[str], env: dict[str, str], *cpus: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [*fr, *cpus, "--", "node", "sweep.cjs", "pages", "{cpus}"],
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_elastic_sweeps_side_by_side_share_the_budget_and_a_fixed_one_waits(
    env: dict[str, str], tmp_path: Path
) -> None:
    """Budget 9, one command at most 5: two `--cpus 1-6` sweeps get 5 and 4 in their argv, a
    `--cpus 4` waits until CPUs are free, and `--cpus 6` is refused at once."""
    fr = _node(tmp_path)
    started: list[subprocess.Popen[str]] = []
    try:
        for want in ("5", "4"):
            started.append(_sweep(fr, env, "--cpus", "1-6"))
            assert _line(started[-1].stdout) == f"sweep.cjs pages {want}\n"
        fixed = _sweep(fr, env, "--cpus", "4")
        started.append(fixed)
        assert "waiting: " in _line(fixed.stderr)
        refused = _steady(fr, env, "--cpus", "6", "--", "node", "sweep.cjs", "pages", "6")
        assert refused.returncode == 2 and refused.stdout == "", refused.stderr
        first = started[0]
        assert first.stdin is not None
        first.stdin.close()
        assert first.wait(30) == 0
        assert _line(fixed.stdout) == "sweep.cjs pages 4\n"
    finally:
        for proc in started:
            proc.kill()
            proc.communicate(timeout=30)
