"""A pytest session ended by a signal says so on its last line (gh#1942).

pytest installs no handler for SIGTERM or SIGHUP, so a session that `timeout` or a harness
ended left a log that merely stops. This plugin prints how far the session got and then
dies of the same signal, so the exit status stays the signal's. `tests/conftest.py` loads
it; SIGKILL cannot be handled, which is why the documented command form
(`fr.harness.long_commands`) also records the exit status outside the log.
"""

from __future__ import annotations

import os
import signal
import subprocess
from types import FrameType

import pytest
from fr.run.evidence.suite_end import KILLED_PREFIX  # one definition: the line fr refuses

SIGNALS = (signal.SIGTERM, signal.SIGHUP)


class KilledSession:
    def __init__(self) -> None:
        self.pid = os.getpid()
        self.out = os.dup(1)  # fd 1 itself is pytest's capture file while a test runs
        self.finished = 0
        self.session: pytest.Session | None = None
        self.taken = [s for s in SIGNALS if signal.getsignal(s) is signal.SIG_DFL]
        for signum in self.taken:
            signal.signal(signum, self.ended)

    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionstart(self, session: pytest.Session) -> None:
        self.session = session

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "call" or (report.when == "setup" and not report.passed):
            self.finished += 1

    def pytest_unconfigure(self) -> None:
        for signum in self.taken:
            signal.signal(signum, signal.SIG_DFL)
        os.close(self.out)

    def ended(self, signum: int, frame: FrameType | None) -> None:
        if os.getpid() == self.pid:  # a child a test forked inherits the handler, not the session
            self.stop_workers()
            total = self.session.testscollected if self.session else 0
            line = f"\n{KILLED_PREFIX}{signal.Signals(signum).name} after {self.finished} of "
            try:
                os.write(self.out, f"{line}{total} tests — not a result\n".encode())
            except OSError:
                pass  # nobody reads the output any more; the status still tells
        signal.signal(signum, signal.SIG_DFL)
        os.kill(os.getpid(), signum)

    def stop_workers(self) -> None:
        """End the xdist workers first: they share the log and would write below the line."""
        dsession = self.session and self.session.config.pluginmanager.get_plugin("dsession")
        manager = getattr(dsession, "nodemanager", None)
        workers = [g._io.popen for g in manager.group if hasattr(g._io, "popen")] if manager else []
        for worker in workers:
            worker.kill()
        for worker in workers:
            try:
                worker.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass


def pytest_configure(config: pytest.Config) -> None:
    if not hasattr(config, "workerinput"):
        config.pluginmanager.register(KilledSession(), "fr-killed-session")
