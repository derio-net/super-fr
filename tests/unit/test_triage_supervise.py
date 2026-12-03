"""The supervisor's restart policy (spec 2026-11-19-batch-train-truth R11, R13)."""

from __future__ import annotations

import signal
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fr.triage.supervise import CrashLoop, Restart, Stop, restart_decision

NOW = datetime(2026, 11, 19, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize("code", [0, 2, 3])
def test_a_deliberate_exit_code_stops_with_that_code(code: int) -> None:
    assert restart_decision([], NOW, code) == Stop(code)


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_a_clean_stop_after_a_signal_is_deliberate(sig: signal.Signals) -> None:
    # the driver's handler turns SIGINT/SIGTERM into a clean stop (exit 128+n); a child that
    # the signal killed outright (negative returncode) is the same end
    assert restart_decision([], NOW, 128 + sig) == Stop(128 + sig)
    assert restart_decision([], NOW, -sig) == Stop(128 + sig)


@pytest.mark.parametrize("end", [1, 4, 255, -signal.SIGKILL, -signal.SIGSEGV])
def test_another_exit_or_death_is_a_crash_that_restarts(end: int) -> None:
    decision = restart_decision([], NOW, end)
    assert isinstance(decision, Restart)


def test_the_backoff_starts_at_five_seconds_doubles_and_caps_at_five_minutes() -> None:
    delays = []
    history: list[datetime] = []
    for i in range(5):
        decision = restart_decision(history, NOW + timedelta(seconds=i), 1)
        assert isinstance(decision, Restart)
        delays.append(decision.delay)
        history.append(NOW + timedelta(seconds=i))
    assert delays == [5, 10, 20, 40, 80]
    # the cap, with a wide enough window and a short crash-loop limit not reached
    assert restart_decision(history[:2], NOW, 1, base=100.0) == Restart(300.0)


def test_a_sixth_restart_within_thirty_minutes_is_a_crash_loop() -> None:
    history = [NOW - timedelta(minutes=m) for m in (25, 20, 15, 10, 5)]
    assert restart_decision(history, NOW, 1) == CrashLoop(2)
    assert restart_decision(history[1:], NOW, 1) == Restart(80.0)


def test_restarts_older_than_thirty_minutes_fall_out_of_the_window() -> None:
    history = [NOW - timedelta(minutes=m) for m in (95, 90, 80, 60, 31)]
    assert restart_decision(history, NOW, 1) == Restart(5.0)
    history[-1] = NOW - timedelta(minutes=29)
    assert restart_decision(history, NOW, 1) == Restart(10.0)


def test_a_deliberate_end_is_never_a_crash_even_in_a_loop() -> None:
    history = [NOW - timedelta(minutes=m) for m in (4, 3, 2, 1, 0)]
    assert restart_decision(history, NOW, 3) == Stop(3)


def test_a_driver_that_cannot_be_started_is_a_spawn_failed_refusal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.triage.driver_record import load_ledger, load_record
    from fr.triage.supervise import Supervisor

    state = tmp_path / "state"
    state.mkdir()
    sup = Supervisor(lambda pid: [str(tmp_path / "no-such-interpreter")], state, now=lambda: NOW)
    assert sup.run() == 2
    assert load_ledger(state).causes["spawn-failed"].kind == "refusal"
    record = load_record(state)
    assert record is not None and record.last_refusal is not None
    assert record.last_refusal.cause == "spawn-failed"
    assert "spawn-failed" in capsys.readouterr().err


def test_a_record_the_supervisor_cannot_write_is_said_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import driver_record
    from fr.triage.supervise import Supervisor

    def refuse(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(driver_record, "record_failure", refuse)
    sup = Supervisor(lambda pid: [], tmp_path, now=lambda: NOW)
    sup._ledger("crash", "crash:1", "the driver ended with 1")
    sup._ledger("crash", "crash:1", "the driver ended with 1")
    err = capsys.readouterr().err
    assert err.count("disk full") == 1


def test_a_board_render_failure_after_a_refusal_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.triage.supervise import Supervisor

    def render() -> None:
        raise RuntimeError("render broke")

    sup = Supervisor(lambda pid: [], tmp_path, now=lambda: NOW, on_refusal=render)
    sup._refuse("crash-loop", "the driver keeps crashing")  # no exception escapes
    lines = [x for x in capsys.readouterr().err.splitlines() if x.startswith("transient:")]
    assert len(lines) == 1
    assert "board" in lines[0] and "render broke" in lines[0]
    logged = (tmp_path / "drive.log").read_text()
    assert "transient" in logged and "render broke" in logged


def test_a_board_render_failure_with_no_message_names_the_exception(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.triage.supervise import Supervisor

    def render() -> None:
        raise RuntimeError()

    sup = Supervisor(lambda pid: [], tmp_path, now=lambda: NOW, on_refusal=render)
    sup._refuse("crash-loop", "the driver keeps crashing")
    err = capsys.readouterr().err
    assert "board" in err and "RuntimeError" in err


def test_a_record_write_failing_with_no_message_names_the_exception(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.triage.supervise import Supervisor

    def write() -> None:
        raise OSError()

    sup = Supervisor(lambda pid: [], tmp_path, now=lambda: NOW)
    sup._best_effort("the driver record", write)
    assert "OSError" in capsys.readouterr().err
