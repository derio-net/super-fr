"""`fr hosts run`: a command gets CPUs from the host's budget, then becomes that command (spec
2026-12-batch-compute-admission R3-R6, R8, R10).

Its options end at `--`; everything after is the command. It asks, waits, says on stderr what
it was granted and why, and then `exec`s the command: the same process, standard streams,
signals and directory, and the command's own exit status. The lock of its reservation is the one
descriptor the command inherits, so the reservation lasts until nothing of the command is left.
Only with `--container` does fr stay as the parent: the command's processes in a container carry
neither the lock nor the id, so fr frees the CPUs when it returns. Until the command has
started, every way out frees them: an error, a signal, a stderr that is closed.

Just before it becomes the command it starts a helper that measures what the command uses and
says so when that stays above the grant (spec 2027-01-batch-custom-compute-budget R5): not for a
`--container` command, and not when a reservation around it is measured already. When the helper
does not start, one line says why, and the command runs all the same.

Exit codes before the command runs: 2 a wrong request, a refused one or a file that cannot be
used; 75 a wait that ran out; 127 a command that cannot be found, 126 one that cannot be run;
130 a Ctrl-C.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import signal
import subprocess
import sys
from typing import Annotated, Any, NoReturn

import typer

from fr.capacity.compute_config import read_budget
from fr.capacity.host_compute import (
    WAITED_OUT,
    Grant,
    HostCompute,
    Killed,
    NotGranted,
    ask_for,
    host_compute,
    take,
    wait_seconds,
    working_directory,
)
from fr.capacity.ledger import ledger_dir
from fr.capacity.model import CapacityError, ComputeAsk
from fr.capacity.parallel import Asked, asked, fit, program, undeclared
from fr.capacity.use import window_of
from fr.capacity.watch import measured, start

NOT_FOUND = 127
CANNOT_RUN = 126
FORWARDED = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def _say(line: str) -> None:
    typer.echo(f"fr hosts run: {' '.join(line.split())}", err=True)


def _say_last(line: str) -> None:
    """`_say` where the exit status is settled: a stderr that is closed cannot change it, also
    not when Python flushes it at the end."""
    try:
        _say(line)
    except OSError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), 2)


def _stop(line: str, code: int) -> NoReturn:
    _say_last(line)
    raise typer.Exit(code)


def _cpus(text: str) -> tuple[int, int | None]:
    """`N` or `MIN-MAX`: the most asked and the least, None when fr derives it."""
    low, dash, high = text.partition("-")
    if not (low.isdigit() and (not dash or high.isdigit())):
        _stop(f"--cpus {text!r} is neither a number nor MIN-MAX", 2)
    least, most = int(low), int(high) if dash else int(low)
    if least < 1 or most < least:
        _stop(f"--cpus {text!r}: each number is at least 1, and MIN is at most MAX", 2)
    return most, least if dash else None


def _found(argv: list[str], env: dict[str, str]) -> str:
    """The program *argv* runs, or exit 127 or 126 as a shell does."""
    program = argv[0]
    if os.sep in program:
        if not os.path.exists(program):
            _stop(f"{program}: not found", NOT_FOUND)
        if os.path.isdir(program) or not os.access(program, os.X_OK):
            _stop(f"{program}: cannot be run", CANNOT_RUN)
        return program
    path = shutil.which(program, path=env.get("PATH", os.defpath))
    if path is None:
        _stop(f"{program}: not found", NOT_FOUND)
    return path


def _ask(
    argv: list[str],
    env: dict[str, str],
    said: Asked,
    cpus: tuple[int, int | None] | None,
    container: bool,
) -> ComputeAsk:
    count, least = (said.count, None) if cpus is None else cpus
    return ask_for(
        argv,
        env,
        working_directory(),
        command=said.command,
        tool=said.tool,
        asked=count,
        least=least,
        lowerable=said.lowerable,
        workers=said.workers,
        container=container,
    )


def _cannot_start(argv: list[str], exc: OSError) -> NoReturn:
    """The exit of a command that the system refused to start, as a shell's."""
    code = NOT_FOUND if isinstance(exc, FileNotFoundError) else CANNOT_RUN
    _stop(f"{argv[0]}: {exc.strerror}", code)


def _foreground() -> bool:
    """Whether fr is in its controlling terminal's foreground group, to which the terminal
    itself sends the Ctrl-C that the command, in the same group, then gets once already; with
    no controlling terminal, or a closed one, it is not. A `kill -INT` of fr from elsewhere
    while it is in the foreground cannot be told from a Ctrl-C and is not passed on either."""
    try:
        fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        return os.tcgetpgrp(fd) == os.getpgrp()
    except OSError:
        return False
    finally:
        os.close(fd)


class _Signals:
    """What SIGINT, SIGTERM and SIGHUP do to fr while it is there (one that fr was started to
    ignore stays ignored: nohup, a background job). Before the command starts the first of them
    raises, so that the claim is given up, and a later one does not cut that short; while a
    `--container` command starts they are kept, and once it runs they are passed on to it. A
    Ctrl-C from the terminal fr is in the foreground of reaches the command without fr."""

    def __init__(self) -> None:
        self.child: subprocess.Popen[bytes] | None = None
        self.keep = False
        self._kept: list[int] = []
        self._before: dict[int, Any] = {}

    def __enter__(self) -> _Signals:
        for number in FORWARDED:
            before = signal.getsignal(number)
            if before != signal.SIG_IGN:
                self._before[number] = before
                signal.signal(number, self._on)
        return self

    def __exit__(self, *_exc: object) -> None:
        for number, before in self._before.items():
            signal.signal(number, before)

    def _on(self, number: int, _frame: object) -> None:
        if self.child is None and not self.keep:
            self.keep = True
            raise KeyboardInterrupt if number == signal.SIGINT else Killed(number)
        if number == signal.SIGINT and _foreground():  # asked now: `fg` may have moved it
            return
        if self.child is None:
            self._kept.append(number)
        else:
            self._pass_on(self.child, number)

    @staticmethod
    def _pass_on(child: subprocess.Popen[bytes], number: int) -> None:
        with contextlib.suppress(OSError):  # one that runs as another user (sudo) may refuse it
            child.send_signal(number)

    def start(self, path: str, argv: list[str], env: dict[str, str], lock: int) -> None:
        """Run the command as the child, which inherits *lock*."""
        self.keep = True
        try:
            self.child = subprocess.Popen([path, *argv[1:]], env=env, pass_fds=(lock,))
        except OSError as exc:
            _cannot_start(argv, exc)
        for number in self._kept:
            self._pass_on(self.child, number)

    def become(self, path: str, argv: list[str], env: dict[str, str]) -> NoReturn:
        """Become the command, with these signals at their defaults: SIGPIPE and SIGXFSZ, which
        Python ignores and the command would inherit so, and those fr handles, since one that
        came just before the `exec` would be lost."""
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.flush()
        python_ignores = [getattr(signal, n) for n in ("SIGPIPE", "SIGXFSZ") if hasattr(signal, n)]
        before = {n: signal.signal(n, signal.SIG_DFL) for n in (*python_ignores, *self._before)}
        try:
            os.execve(path, argv, env)
        except OSError as exc:
            for number, had in before.items():
                signal.signal(number, had)
            _cannot_start(argv, exc)


def _measure(
    argv: list[str], env: dict[str, str], said: Asked, ask: ComputeAsk, grant: Grant
) -> str | None:
    """Start the helper of *grant*, unless a reservation around it is measured already; why it
    did not start, if so."""
    root = ledger_dir()
    if measured(root, ask.chain):
        return None
    try:
        most = read_budget().per_command
    except CapacityError as exc:  # `compute.yaml` was broken since the grant
        return str(exc)
    return start(
        root,
        grant.hold.id,
        grant.hold.granted,
        program(argv, said),
        most,
        window_of(env.get("FR_COMPUTE_OVERUSE_SECONDS")),
    )


def _free(cap: HostCompute, grant: Grant) -> None:
    """Free the CPUs of a command that returned or never started; a ledger fr cannot use is
    said, and changes no exit status."""
    try:
        cap.returned(grant)
    except (CapacityError, OSError) as exc:
        _say_last(f"its CPUs could not be freed: {exc}; `fr hosts capacity` shows the reservation")


def _run(
    signals: _Signals, argv: list[str], cpus: str | None, wait: float | None, container: bool
) -> int:
    """Ask, wait and run *argv*; the status of a `--container` command, 128 plus the number for
    a signal. Any other command replaces this process."""
    env = dict(os.environ)
    grant: Grant | None = None
    cap = host_compute()
    try:
        seconds = wait_seconds(wait, env)
        said = asked(argv, env, os.cpu_count())
        limits = None if cpus is None else _cpus(cpus)
        ask = _ask(argv, env, said, limits, container)
        path = _found(argv, env)
        grant, granted = take(cap, ask, seconds, _say)
        fitted = fit(argv, env, grant.hold.granted)
        lowered = f"; lowered: {', '.join(fitted.lowered)}" if fitted.lowered else ""
        _say(f"{granted}{lowered}")
        note = undeclared(argv, said, limits, grant.hold.granted)
        if note is not None:
            _say(note)
        run_env = {**fitted.env, **grant.env}
        if not container:
            unmeasured = _measure(argv, env, said, ask, grant)
            if unmeasured is not None:
                _say(f"its CPU use is not measured: {unmeasured}")
            signals.become(path, fitted.argv, run_env)
        signals.start(path, fitted.argv, run_env, grant.fd)
    except BaseException:
        if grant is not None:  # nothing was started on it
            signals.keep = True
            _free(cap, grant)
        raise
    assert signals.child is not None
    status = signals.child.wait()
    _free(cap, grant)
    return status if status >= 0 else 128 - status


def run_cmd(
    command: Annotated[
        list[str] | None, typer.Argument(help="The command, after `--`.", show_default=False)
    ] = None,
    cpus: Annotated[
        str | None,
        typer.Option(
            "--cpus",
            help="CPUs to ask for: N, or MIN-MAX. Default: what the command line asks, else 1.",
        ),
    ] = None,
    wait: Annotated[
        float | None,
        typer.Option(
            "--wait",
            help="Seconds to wait at most (default: FR_COMPUTE_WAIT, else 1800; 0: not at all).",
        ),
    ] = None,
    container: Annotated[
        bool,
        typer.Option(
            "--container",
            help="The command works in a container: fr stays its parent and frees the CPUs "
            "when it returns.",
        ),
    ] = False,
) -> None:
    """Run a command with CPUs from this host's budget: ask, wait, then become the command.

    `fr hosts run [--cpus N|MIN-MAX] [--wait SECONDS] [--container] -- CMD ...`. A worker
    count on the line (pytest -n, make -j, ninja, cargo) is fitted to the grant; `{cpus}` in
    an argument becomes it. Works with or without a reserved session."""
    if not command:
        _stop("no command: `fr hosts run [options] -- CMD ...`", 2)
    try:
        with _Signals() as signals:
            status = _run(signals, list(command), cpus, wait, container)
    except CapacityError as exc:
        _stop(str(exc), 2)
    except NotGranted as exc:
        _stop(str(exc), WAITED_OUT if exc.waited_out else 2)
    except OSError as exc:  # fr's own stderr is closed: nobody would know what it waits for
        _stop(f"nothing ran: {exc}", 2)
    except KeyboardInterrupt:
        _stop("interrupted before the command started; nothing ran", 128 + signal.SIGINT)
    except Killed as exc:
        name = signal.Signals(exc.number).name
        _say_last(f"ended by {name} before the command started; nothing ran")
        os.kill(os.getpid(), exc.number)  # its own action again, so the caller sees the signal
        raise typer.Exit(128 + exc.number) from None
    raise typer.Exit(status)
