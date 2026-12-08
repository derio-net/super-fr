# ruff: noqa: F811 - the ops gate tests' fixtures are imported by name
"""`fr ops gate` and `fr tester gate` pass their ops-branch pushes and their housekeeping PR
through the remote-write gate, asking at most once per invocation, at its first push (spec
2026-11-30-push-settings-gate R7, Design §E). The ops gate tests' fakes; the remote gate's
prompt is the placement tests' fake terminal."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.commands import ops_gate_cmd, tester_cmd
from fr.git_policy.writer import RemoteWriteGate
from fr.ops.gate import GateResult, Housekeeping, StageFailed, archive_and_publish, push_branch
from fr.settings.model import Settings
from fr.tester import gate as tester_engine

from tests.unit.test_ops_gate import _gate, ops_root  # noqa: F401
from tests.unit.test_ops_gate_cmd import gate_repo  # noqa: F401
from tests.unit.test_placement_move_push_gate import FakePrompt

OPS = "chore/ops-p"
HK = Housekeeping(scope="ops", title="t", who="The DevOps stage", what="w", rerun="r")


def _pushes(tree: Any) -> list[str]:
    return [b for k, b in tree.calls if k == "push"]


def _created(forge: Any) -> list[Any]:
    return [c for c in forge.calls if c[0] == "pr_create"]


def _walk(gate: Any, tree: Any) -> None:
    """Stage 3's publish, a refresh merge's publish, then the archive's push and PR."""
    gate.publish(tree)
    push_branch(gate, tree)
    archive_and_publish(gate, tree, HK, open_when_held=True)


def test_ask_asks_once_at_the_first_push_naming_the_ops_push_and_the_pr(ops_root: Path) -> None:
    gate, _host, tree, forge, *_ = _gate(ops_root, up=True)
    prompt = FakePrompt(terminal=True, answer=True)
    gate.remote = RemoteWriteGate("ask", "ask", prompt)
    _walk(gate, tree)
    (question,) = prompt.asked
    assert f"push branch {OPS} to origin" in question and f"open a PR from {OPS}" in question
    assert _pushes(tree) == [OPS, OPS, OPS] and len(_created(forge)) == 1


def test_a_declined_answer_stops_before_any_push(ops_root: Path) -> None:
    gate, _host, tree, forge, *_ = _gate(ops_root, up=True)
    gate.remote = RemoteWriteGate("ask", "auto", FakePrompt(terminal=True, answer=False))
    with pytest.raises(StageFailed) as caught:
        gate.publish(tree)
    assert caught.value.code == 2 and "declined" in caught.value.why
    with pytest.raises(StageFailed):
        push_branch(gate, tree)
    assert _pushes(tree) == [] and _created(forge) == []


def test_no_terminal_refuses_before_any_push(ops_root: Path) -> None:
    gate, _host, tree, forge, *_ = _gate(ops_root, up=True)
    gate.remote = RemoteWriteGate("ask", "ask", FakePrompt(terminal=False))
    with pytest.raises(StageFailed) as caught:
        archive_and_publish(gate, tree, HK, open_when_held=True)
    assert caught.value.code == 2 and "git.push: ask" in caught.value.why
    assert _pushes(tree) == [] and _created(forge) == []


def test_pr_ask_alone_asks_at_the_housekeeping_pr(ops_root: Path) -> None:
    gate, _host, tree, forge, *_ = _gate(ops_root, up=True)
    prompt = FakePrompt(terminal=True, answer=True)
    gate.remote = RemoteWriteGate("auto", "ask", prompt)
    _walk(gate, tree)
    (question,) = prompt.asked
    assert f"open a PR from {OPS}" in question and "push branch" not in question
    assert len(_created(forge)) == 1


def test_a_declined_pr_says_the_pushes_stand(ops_root: Path) -> None:
    """Review p2-r1: under push auto and pr ask the decline comes after the ops-branch
    pushes, so the refusal must not claim nothing was pushed."""
    gate, _host, tree, forge, *_ = _gate(ops_root, up=True)
    gate.remote = RemoteWriteGate("auto", "ask", FakePrompt(terminal=True, answer=False))
    with pytest.raises(StageFailed) as caught:
        _walk(gate, tree)
    assert caught.value.code == 2
    assert "pushes stand; no PR was opened" in caught.value.why
    assert "nothing was pushed" not in caught.value.why
    assert _pushes(tree) and _created(forge) == []


def test_a_declined_push_says_nothing_was_pushed(ops_root: Path) -> None:
    gate, _host, tree, forge, *_ = _gate(ops_root, up=True)
    gate.remote = RemoteWriteGate("ask", "ask", FakePrompt(terminal=True, answer=False))
    with pytest.raises(StageFailed) as caught:
        _walk(gate, tree)
    assert "was not pushed and no PR was opened" in caught.value.why
    assert _pushes(tree) == [] and _created(forge) == []


@pytest.mark.parametrize("remote", ["auto", None], ids=["auto", "no gate"])
def test_auto_or_no_gate_asks_nothing_and_publishes_as_before(
    ops_root: Path, remote: str | None
) -> None:
    gate, _host, tree, forge, *_ = _gate(ops_root, up=True)
    prompt = FakePrompt(terminal=False)
    if remote is not None:
        gate.remote = RemoteWriteGate(remote, remote, prompt)
    _walk(gate, tree)
    assert prompt.asked == [] and _pushes(tree) == [OPS, OPS, OPS] and len(_created(forge)) == 1


# --- the commands build one gate per invocation, through the prompt each holds ---------


class _Eff:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings


def _settings(monkeypatch: pytest.MonkeyPatch, **git: str) -> list[Path]:
    """Fake the settings; returns every root they were read for (l-tests-r2: the gate
    reads the product repo whose branch it pushes and whose PR it opens)."""
    import fr.settings as settings_mod

    value = Settings.model_validate({"schema": 3, "git": git} if git else {"schema": 3})
    roots: list[Path] = []

    def load(root: Path) -> _Eff:
        roots.append(Path(root).resolve())
        return _Eff(value)

    monkeypatch.setattr(settings_mod, "load_settings", load)
    return roots


def _broken_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    import fr.settings as settings_mod
    from fr.settings import SettingsError

    def broken(_root: Path) -> Any:
        raise SettingsError(".fr/settings.yaml: unreadable")

    monkeypatch.setattr(settings_mod, "load_settings", broken)


class _BothPrompt(FakePrompt):
    def ask(self, text: str) -> str:
        self.asked.append(text)
        return ""


def test_ops_gate_hands_the_gate_its_own_prompt(
    gate_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.cli import app
    from fr.ops import gate as engine
    from typer.testing import CliRunner

    roots = _settings(monkeypatch, push="ask")
    prompt = _BothPrompt(terminal=True)
    monkeypatch.setattr(ops_gate_cmd, "_prompt", lambda: prompt)
    seen: list[Any] = []
    monkeypatch.setattr(engine, "run", lambda g: seen.append(g) or GateResult(True))
    result = CliRunner().invoke(app, ["ops", "gate", "--run", "run-1", "--yes"])
    assert result.exit_code == 0, result.output
    assert roots and set(roots) == {gate_repo.resolve()}
    (g,) = seen
    assert isinstance(g.remote, RemoteWriteGate)
    assert g.remote.prompt is prompt and g.prompt is prompt
    assert g.remote.modes == {"push": "ask", "pr": "auto"}


def test_tester_gate_hands_the_gate_its_own_prompt(
    gate_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    from tests.unit.test_ops_gate import FakeForge

    monkeypatch.setenv("FR_TESTER_GATE_DIR", str(tmp_path / "tester-state"))
    monkeypatch.setattr(tester_cmd, "_interactive", lambda: True)
    monkeypatch.setattr(tester_cmd, "_forge", lambda url: FakeForge())
    roots = _settings(monkeypatch, pr="ask")
    prompt = _BothPrompt(terminal=True)
    monkeypatch.setattr(tester_cmd, "_prompt", lambda: prompt)
    seen: list[Any] = []
    monkeypatch.setattr(tester_engine, "run", lambda g: seen.append(g) or GateResult(True))
    result = CliRunner().invoke(app, ["tester", "gate", "--run", "run-1", "--yes"])
    assert result.exit_code == 0, result.output
    assert roots and set(roots) == {gate_repo.resolve()}
    (g,) = seen
    assert isinstance(g.remote, RemoteWriteGate)
    assert g.remote.prompt is prompt and g.prompt is prompt
    assert g.remote.modes == {"push": "auto", "pr": "ask"}


def test_ops_gate_refuses_an_unreadable_settings_file_before_its_walk(
    gate_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r3: the loader's SettingsError refuses (exit 2); the walk, which makes every
    push and the PR, never starts."""
    from fr.cli import app
    from fr.ops import gate as engine
    from typer.testing import CliRunner

    _broken_settings(monkeypatch)
    prompt = _BothPrompt(terminal=True)
    monkeypatch.setattr(ops_gate_cmd, "_prompt", lambda: prompt)
    seen: list[Any] = []
    monkeypatch.setattr(engine, "run", lambda g: seen.append(g) or GateResult(True))
    result = CliRunner().invoke(app, ["ops", "gate", "--run", "run-1", "--yes"])
    assert result.exit_code == 2, result.output
    assert "unreadable" in result.output
    assert seen == [] and prompt.asked == []


def test_tester_gate_refuses_an_unreadable_settings_file_before_its_walk(
    gate_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    from tests.unit.test_ops_gate import FakeForge

    monkeypatch.setenv("FR_TESTER_GATE_DIR", str(tmp_path / "tester-state"))
    monkeypatch.setattr(tester_cmd, "_interactive", lambda: True)
    forge = FakeForge()
    monkeypatch.setattr(tester_cmd, "_forge", lambda url: forge)
    _broken_settings(monkeypatch)
    prompt = _BothPrompt(terminal=True)
    monkeypatch.setattr(tester_cmd, "_prompt", lambda: prompt)
    seen: list[Any] = []
    monkeypatch.setattr(tester_engine, "run", lambda g: seen.append(g) or GateResult(True))
    result = CliRunner().invoke(app, ["tester", "gate", "--run", "run-1", "--yes"])
    assert result.exit_code == 2, result.output
    assert "unreadable" in result.output
    assert seen == [] and prompt.asked == []
