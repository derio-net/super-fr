"""gh#1942: ending `fr isolation exec` ends its command in the container too."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from fr.isolation.exec_signals import EXEC_ID, run_passing_signals
from fr.isolation.local import LocalWorktreeDevcontainerTarget

from tests.unit.test_isolation import FakeRunner, _upped


def _sends(argv: list[str]) -> bool:
    return argv[:2] == ["devcontainer", "exec"] and "sh" in argv


@pytest.mark.parametrize("reached", [True, False], ids=["reached", "not-running"])
def test_a_signal_is_passed_to_the_marked_command(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    reached: bool,
) -> None:
    _, _, _, st = _upped(tmp_path, monkeypatch)
    fake = FakeRunner(stdout={"docker": "cid1 running"})
    calls: list[list[str]] = []
    ended_itself = []

    def run(argv, **kw):  # type: ignore[no-untyped-def]
        calls.append(argv)
        if _sends(argv):
            return subprocess.CompletedProcess(argv, 0 if reached else 1, "", "")
        if argv[:2] == ["devcontainer", "exec"]:
            os.kill(os.getpid(), signal.SIGTERM)
            ended_itself.append(True)
        kw.pop("timeout", None)
        return fake(argv, **kw)

    before = signal.getsignal(signal.SIGTERM)
    assert LocalWorktreeDevcontainerTarget(st.repo_root, runner=run).exec(st, ["sleep", "9"]) == 143

    assert signal.getsignal(signal.SIGTERM) is before
    assert bool(ended_itself) is reached
    assert ("may still be running" in capsys.readouterr().err) is not reached
    (call,) = [c for c in calls if c[:2] == ["devcontainer", "exec"] and not _sends(c)]
    assert call[-2:] == ["sleep", "9"]
    mark = next(a for a in call if a.startswith("--remote-env=")).removeprefix("--remote-env=")
    sent = [c for c in calls if _sends(c)]
    assert len(sent) == (1 if reached else 2)
    for send in sent:
        assert [f"{EXEC_ID}={send[-2]}", send[-1]] == [mark, "TERM"]


def test_a_second_signal_gives_the_run_up() -> None:
    def run() -> int:
        os.kill(os.getpid(), signal.SIGTERM)
        os.kill(os.getpid(), signal.SIGINT)
        raise AssertionError("went on")

    sent: list[str] = []
    assert run_passing_signals(run, lambda name: not sent.append(name)) == 130
    assert sent == ["TERM", "INT"]


def test_an_ignored_hangup_stays_ignored() -> None:
    """`nohup fr isolation exec …` runs on."""
    script = (
        "import os, signal\n"
        "from fr.isolation.exec_signals import run_passing_signals\n"
        "signal.signal(signal.SIGHUP, signal.SIG_IGN)\n"
        "print(run_passing_signals(lambda: os.kill(os.getpid(), signal.SIGHUP) or 0, bool))\n"
    )
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert out.stdout == "0\n", out.stderr
