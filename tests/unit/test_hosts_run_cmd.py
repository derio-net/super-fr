"""`fr hosts run` with real child processes (spec 2026-12-batch-compute-admission R3, R4, R10).

Each case runs `python -m fr hosts run` in a child: the command replaces that process, so it
could never run inside the test's own. The ledger and `compute.yaml` are the test's own
(budget 9, one command at most 5)."""

from __future__ import annotations

import contextlib
import os
import select
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.capacity.alive import read_processes
from fr.capacity.compute_config import Budget
from fr.capacity.host_compute import FileHostCompute
from fr.capacity.ledger import ledger_dir
from fr.capacity.model import ComputeAsk, Unread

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


def _holds() -> list[str]:
    import json

    path = ledger_dir() / "compute.json"
    return [h["id"] for h in json.loads(path.read_text())["holds"]] if path.exists() else []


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
        assert (ledger_dir() / "compute" / f"{hold}.lock").exists()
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


# -- --container --------------------------------------------------------------------------------


def test_a_container_command_exits_with_its_status_and_is_freed(env: dict[str, str]) -> None:
    done = _run(env, "--container", "--", "sh", "-c", "exit 3")
    assert done.returncode == 3, done.stderr
    assert _holds() == []


def test_a_container_command_is_passed_sigterm_and_fr_exits_128_plus_n(
    env: dict[str, str],
) -> None:
    proc = subprocess.Popen(
        _fr(
            "--container", "--", PY, "-c", "import time; print('ready', flush=True); time.sleep(30)"
        ),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None and proc.stdout.readline().strip() == "ready"
        assert len(_holds()) == 1
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(30) == 128 + signal.SIGTERM
        assert _holds() == []
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(30)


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
        while b"count" not in out and time.monotonic() < deadline:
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
import os, signal, subprocess, sys, tempfile
from fr.commands import hosts_run_cmd as cmd

class Cap:
    def returned(self, grant):
        print("returned", flush=True)

class Grant:
    fd = os.open(tempfile.mkstemp()[1], os.O_RDONLY)

real = subprocess.Popen

def early(*args, **kw):  # a SIGTERM lands while the child is being started
    os.kill(os.getpid(), signal.SIGTERM)
    return real(*args, **kw)

subprocess.Popen = early
try:
    cmd._contained(Cap(), Grant(), "/bin/sleep", ["sleep", "30"], dict(os.environ))
except SystemExit as exc:
    sys.exit(exc.code)
except BaseException as exc:  # typer.Exit
    sys.exit(getattr(exc, "exit_code", 99))
"""


def test_a_signal_while_the_container_command_starts_is_passed_on(env: dict[str, str]) -> None:
    done = subprocess.run([PY, "-c", _EARLY], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 128 + signal.SIGTERM, (done.returncode, done.stderr)
    assert "returned" in done.stdout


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
        while b"count" not in out and time.monotonic() < deadline:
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
