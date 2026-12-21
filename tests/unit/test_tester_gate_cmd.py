"""`fr tester gate`: the command's refusals, preview and exit codes (spec
2026-11-29-tester-gate-walker R9, R17); the sequencer is `test_tester_gate.py`'s."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import tester_cmd
from fr.ops.gate import GateResult
from fr.tester import gate as tester_engine
from typer.testing import CliRunner

from tests.unit.test_ops_cli import _repo
from tests.unit.test_ops_gate import FakeForge
from tests.unit.test_ops_gate_cmd import _with_run

runner = CliRunner()


@pytest.fixture
def gate_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = _repo(tmp_path / "r")
    _with_run(root)
    monkeypatch.chdir(root)
    monkeypatch.setenv("FR_TESTER_GATE_DIR", str(tmp_path / "tester-state"))
    monkeypatch.setattr(tester_cmd, "_interactive", lambda: True)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: "derio-net/super-fr")
    monkeypatch.setattr("fr._hosts.origin_hostname", lambda root: "github.com")
    forge = FakeForge()
    monkeypatch.setattr(tester_cmd, "_forge", lambda url: forge)
    return root


def _gate(*args: str) -> Any:
    return runner.invoke(app, ["tester", "gate", *args])


def test_refuses_a_non_interactive_context(
    gate_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tester_cmd, "_interactive", lambda: False)
    preview = _gate("--run", "run-1")
    assert preview.exit_code == 0 and "PR #5" in preview.output
    result = _gate("--run", "run-1", "--yes")
    assert result.exit_code == 2
    assert "terminal" in result.output


def test_without_yes_it_previews(gate_repo: Path) -> None:
    result = _gate("--run", "run-1")
    assert result.exit_code == 0, result.output
    assert "PR #5" in result.output and "chore/" in result.output
    assert "tester: held" in result.output
    assert "nothing done" in result.output


def test_an_unknown_run_is_refused(gate_repo: Path) -> None:
    result = _gate("--run", "nope")
    assert result.exit_code == 2 and "nope" in result.output


def test_a_run_with_no_pr_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _repo(tmp_path / "r")
    _with_run(root, pr=None)
    monkeypatch.chdir(root)
    monkeypatch.setattr(tester_cmd, "_interactive", lambda: True)
    result = _gate("--run", "run-1")
    assert result.exit_code == 2 and "PR" in result.output


@pytest.mark.parametrize(
    ("result", "code"),
    [
        (GateResult(True), 0),
        (GateResult(True, handoff="fr ops gate --run run-1"), 0),
        (GateResult(False, code=1, why="stopped"), 1),
        (GateResult(False, code=2, why="refused"), 2),
    ],
)
def test_exit_codes(
    gate_repo: Path, monkeypatch: pytest.MonkeyPatch, result: GateResult, code: int
) -> None:
    monkeypatch.setattr(tester_engine, "run", lambda gate: result)
    assert _gate("--run", "run-1", "--yes").exit_code == code


def test_reset_step_forgets_the_step_first(
    gate_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.tester.state import HostTesterState, tester_state_path

    state = HostTesterState(tester_state_path(gate_repo, "run-1"))
    state.start(2)
    monkeypatch.setattr(tester_engine, "run", lambda gate: GateResult(True))
    result = _gate("--run", "run-1", "--reset-step", "2", "--yes")
    assert result.exit_code == 0, result.output
    assert state.started(2) is None


def test_the_help_names_the_answers() -> None:
    flat = " ".join(runner.invoke(app, ["tester", "gate", "--help"]).output.split())
    assert "`dev <deviation>`" in flat and "--reset-step" in flat


def test_reset_step_without_yes_changes_nothing(gate_repo: Path) -> None:
    from fr.tester.state import HostTesterState, tester_state_path

    state = HostTesterState(tester_state_path(gate_repo, "run-1"))
    state.start(2)
    result = _gate("--run", "run-1", "--reset-step", "2")
    assert result.exit_code == 2 and "--yes" in result.output
    assert state.started(2) is not None


@pytest.mark.parametrize("error", ["settings", "ops"])
def test_an_unreadable_exit_is_refused_naming_it(
    gate_repo: Path, monkeypatch: pytest.MonkeyPatch, error: str
) -> None:
    """l-errors-r3: devops_gated raising is a refusal, exit 2, never a traceback."""
    from fr.ops.load import OpsLoadError
    from fr.settings import SettingsError

    exc = SettingsError("bad settings") if error == "settings" else OpsLoadError("bad ops")

    def broken(root: Path, state: Any) -> bool:
        raise exc

    monkeypatch.setattr("fr.run.closeout.devops_gated", broken)
    result = _gate("--run", "run-1")
    assert result.exit_code == 2, result.output
    assert "the run's exit cannot be read: bad" in result.output
