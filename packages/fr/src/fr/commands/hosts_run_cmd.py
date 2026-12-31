"""`fr hosts run`: a command gets CPUs from the host's budget, then becomes that command (spec
2026-12-batch-compute-admission R3-R6, R8, R10).

Its options end at `--`; everything after is the command. It asks, waits, says on stderr what
it was granted and why, and then `exec`s the command: the same process, standard streams,
signals and directory, and the command's own exit status. The lock of its reservation is the one
descriptor the command inherits, so the reservation lasts until nothing of the command is left.
Only with `--container` does fr stay as the parent: the command's processes in a container carry
neither the lock nor the id, so fr frees the CPUs when it returns.

Exit codes before the command runs: 2 a wrong request, a refused one or a ledger that cannot be
used; 75 a wait that ran out; 127 a command that cannot be found, 126 one that cannot be run.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import shutil
import signal
import sys
from typing import Annotated, NoReturn

import typer

from fr.capacity.host_compute import Grant, HostCompute, host_compute, ids_in, wait_seconds
from fr.capacity.model import CapacityError, ComputeAsk
from fr.capacity.parallel import asked, fit

WAITED_OUT = 75
NOT_FOUND = 127
CANNOT_RUN = 126
FORWARDED = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)

compute = host_compute
"""The host's CPU ledger; a test builds its own."""


def _say(line: str) -> None:
    typer.echo(f"fr hosts run: {' '.join(line.split())}", err=True)


def _stop(line: str, code: int) -> NoReturn:
    _say(line)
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


def _ask(argv: list[str], env: dict[str, str], cpus: str | None, container: bool) -> ComputeAsk:
    said = asked(argv, env, os.cpu_count())
    count, lowerable, least = said.count, said.lowerable, None
    if cpus is not None:
        count, least = _cpus(cpus)
        lowerable = said.lowerable or least is not None
    chain = ids_in(env.get("FR_COMPUTE_HOLD", ""))
    outer = env.get("FR_COMPUTE_CPUS", "")
    directory = os.getcwd()
    key = hashlib.sha256("\0".join([directory, *argv]).encode()).hexdigest()
    return ComputeAsk(
        id=f"cpu-{secrets.token_hex(8)}",
        chain=chain,
        command=said.command,
        tool=said.tool,
        directory=directory,
        key=key,
        asked=count,
        least=least,
        lowerable=lowerable,
        workers=said.workers,
        container=container,
        outer_cpus=int(outer) if chain and outer.isdigit() and int(outer) >= 1 else None,
    )


def _exec(
    cap: HostCompute, grant: Grant, path: str, argv: list[str], env: dict[str, str]
) -> NoReturn:
    """Become the command: its lock is the one descriptor it inherits."""
    sys.stdout.flush()
    sys.stderr.flush()
    for name in ("SIGPIPE", "SIGXFSZ"):  # Python ignores both, and the command would inherit it
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.SIG_DFL)
    try:
        os.execve(path, argv, env)
    except OSError as exc:
        cap.returned(grant)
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


def _contained(
    cap: HostCompute, grant: Grant, path: str, argv: list[str], env: dict[str, str]
) -> NoReturn:
    """Run the command as a child, pass it SIGINT, SIGTERM and SIGHUP, and free its CPUs when
    it returns; exit with its status, 128 plus the number for a signal. The handlers are set
    before the child starts, and a signal that lands meanwhile is passed on once it runs. A
    Ctrl-C from the terminal fr is in the foreground of reaches the command without fr."""
    import subprocess

    child: subprocess.Popen[bytes] | None = None
    pending: list[int] = []

    def forward(number: int, _frame: object) -> None:
        if number == signal.SIGINT and _foreground():  # asked now: `fg` may have moved it
            return
        if child is None:
            pending.append(number)
        else:
            child.send_signal(number)

    for number in FORWARDED:
        if signal.getsignal(number) != signal.SIG_IGN:  # nohup, a background job: stays ignored
            signal.signal(number, forward)
    try:
        child = subprocess.Popen([path, *argv[1:]], env=env, pass_fds=(grant.fd,))
    except OSError as exc:
        _free(cap, grant)
        _stop(
            f"{argv[0]}: {exc.strerror}",
            NOT_FOUND if isinstance(exc, FileNotFoundError) else CANNOT_RUN,
        )
    for waiting in pending:
        child.send_signal(waiting)
    status = child.wait()
    _free(cap, grant)
    raise typer.Exit(status if status >= 0 else 128 - status)


def _free(cap: HostCompute, grant: Grant) -> None:
    """Free the CPUs of a returned container command; a ledger fr cannot use is said, and the
    command's own status stays fr's."""
    try:
        cap.returned(grant)
    except CapacityError as exc:
        _say(f"its CPUs could not be freed: {exc}; `fr hosts capacity` shows the reservation")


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
    argv = list(command or [])
    if not argv:
        _stop("no command: `fr hosts run [options] -- CMD ...`", 2)
    env = dict(os.environ)
    try:
        seconds = wait_seconds(wait, env)
        if seconds < 0:
            _stop(f"--wait {wait:g} is below 0", 2)
        ask = _ask(argv, env, cpus, container)
        path = _found(argv, env)
        cap = compute()
        claimed = cap.claim(ask, seconds, report=lambda why: _say(f"waiting: {why}"))
    except CapacityError as exc:
        _stop(str(exc), 2)
    for note in claimed.notes:
        _say(note)
    if claimed.state == "refused":
        _stop(f"refused: {claimed.reason}", 2)
    if claimed.grant is None:
        _stop(f"waited {seconds:g} s, and the command did not start: {claimed.reason}", WAITED_OUT)
    grant = claimed.grant
    fitted = fit(argv, env, grant.hold.granted)
    lowered = f"; lowered: {', '.join(fitted.lowered)}" if fitted.lowered else ""
    _say(f"{grant.hold.id}: {claimed.reason}{lowered}")
    run_env = {**fitted.env, **grant.env}
    if container:
        _contained(cap, grant, path, fitted.argv, run_env)
    _exec(cap, grant, path, fitted.argv, run_env)
