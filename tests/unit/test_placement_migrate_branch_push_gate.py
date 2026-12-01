"""`fr placement migrate-branch` gates its product-branch pushes (spec
2026-11-30-push-settings-gate R4). Local sandboxes only."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.git_policy import product, writer
from fr.placement import drift
from fr.settings.model import Settings
from typer.testing import CliRunner

from tests.unit.test_placement_drift import _home, drifted  # noqa: F401
from tests.unit.test_placement_move_push_gate import FakePrompt


class _Eff:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings


def _settings(monkeypatch: pytest.MonkeyPatch, **git: Any) -> list[Path]:
    """Fake the settings; returns every root they were read for (l-tests-r2: the gate
    reads the workspace whose branch it pushes)."""
    import fr.settings as settings_mod

    value = Settings.model_validate({"schema": 3, "git": git} if git else {"schema": 3})
    roots: list[Path] = []

    def load(root: Path) -> _Eff:
        roots.append(Path(root).resolve())
        return _Eff(value)

    monkeypatch.setattr(settings_mod, "load_settings", load)
    return roots


def _pushes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    pushed: list[str] = []
    real = product.push_product_branch

    def record(root: Path, remote: str, branch: str, **kw: Any) -> Any:
        pushed.append(branch)
        return real(root, remote, branch, **kw)

    monkeypatch.setattr(product, "push_product_branch", record)
    return pushed


def _cli(ws: Path) -> Any:
    return CliRunner().invoke(
        app, ["placement", "migrate-branch"], env={**os.environ, "FR_REPO_ROOT": str(ws)}
    )


def test_ask_with_no_terminal_refuses_before_the_push_with_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _root, ws = drifted(tmp_path)
    roots = _settings(monkeypatch, push="ask")
    prompt = FakePrompt(terminal=False)
    monkeypatch.setattr(drift, "_prompt", lambda: prompt)
    pushed = _pushes(monkeypatch)
    result = _cli(ws)
    assert result.exit_code == 2, result.output
    # the gate's read comes first, before a commit's message template reads quiet's `fr`
    assert roots and roots[0] == Path(ws).resolve()
    text = " ".join(result.output.split())
    assert "git.push: ask" in text and "at a terminal" in text
    assert "fr placement migrate-branch" in text
    assert pushed == [] and prompt.asked == []


def test_auto_pushes_as_before(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _root, ws = drifted(tmp_path)
    _settings(monkeypatch)
    prompt = FakePrompt(terminal=False)
    monkeypatch.setattr(drift, "_prompt", lambda: prompt)
    pushed = _pushes(monkeypatch)
    lines: list[str] = []
    drift.migrate_branch(ws, emit=lines.append)
    assert pushed == ["feat/live"] and prompt.asked == []


def test_ask_with_a_yes_pushes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _root, ws = drifted(tmp_path)
    _settings(monkeypatch, push="ask")
    prompt = FakePrompt()
    monkeypatch.setattr(drift, "_prompt", lambda: prompt)
    pushed = _pushes(monkeypatch)
    drift.migrate_branch(ws, emit=lambda _l: None)
    assert pushed == ["feat/live"] and len(prompt.asked) == 1
    assert "push branch feat/live to origin" in prompt.asked[0]


def test_ask_on_the_quiet_to_repo_push_refuses_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.git_policy.writer import RemoteWriteGate

    _settings(monkeypatch, push="ask")
    pushed: list[str] = []
    monkeypatch.setattr(product, "push_product_branch", lambda *a, **_k: pushed.append(a[2]))
    monkeypatch.setattr(drift, "_refuse_stealth_bound", lambda _r: None)
    monkeypatch.setattr(drift, "_migration_pending", lambda *_a: True)
    monkeypatch.setattr(drift, "_remote", lambda _r: "origin")
    gate = RemoteWriteGate("ask", "auto", FakePrompt(terminal=False))
    with pytest.raises(drift.SettingsError, match="at a terminal"):
        drift._into_repo(tmp_path, "feat/q", lambda _l: None, gate)
    assert pushed == []


def test_an_fr_only_push_into_quiet_never_asks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r2: with no product commit pending, `push_product_branch(code=False)`
    pushes only quiet's `fr`, which is never gated, so no question is asked or refused."""
    from fr.git_policy import push as push_mod
    from fr.git_policy.writer import RemoteWriteGate

    monkeypatch.setattr(drift, "branch_files", lambda _r: (None, []))
    monkeypatch.setattr(drift, "_remote", lambda _r: "origin")
    monkeypatch.setattr(drift, "_migration_pending", lambda *_a: False)
    monkeypatch.setattr(push_mod, "fr_pending", lambda *_a: True)
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(product, "push_product_branch", lambda *a, **kw: calls.append(kw) or ["fr"])
    prompt = FakePrompt(terminal=False)
    gate = RemoteWriteGate("ask", "ask", prompt)
    drift._into_outside(tmp_path, "feat/q", "quiet", lambda _l: None, gate)
    assert calls and calls[0].get("code") is False
    assert prompt.asked == []


def test_stealth_pushes_no_product_branch_and_never_asks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _root, ws = drifted(tmp_path)
    from fr.isolation.marker import marker_at

    marker = dict(marker_at(ws) or {})
    marker["placement"] = "stealth"
    monkeypatch.setattr("fr.isolation.marker.marker_at", lambda _r: marker)

    def no_gate(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("the gate was built under stealth")

    monkeypatch.setattr(writer, "gate_for", no_gate)
    seen: list[str] = []
    monkeypatch.setattr(drift, "_into_stealth", lambda _r, branch, _e: seen.append(branch))
    drift.migrate_branch(ws, emit=lambda _l: None)
    assert seen == ["feat/live"]


def test_an_unreadable_settings_file_refuses_with_exit_2_before_any_push(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r3: the loader's SettingsError refuses (exit 2), nothing pushed."""
    import fr.settings as settings_mod
    from fr.settings import SettingsError

    _root, ws = drifted(tmp_path)

    def broken(_root: Path) -> Any:
        raise SettingsError(".fr/settings.yaml: unreadable")

    monkeypatch.setattr(settings_mod, "load_settings", broken)
    prompt = FakePrompt()
    monkeypatch.setattr(drift, "_prompt", lambda: prompt)
    pushed = _pushes(monkeypatch)
    result = _cli(ws)
    assert result.exit_code == 2, result.output
    assert "unreadable" in result.output
    assert pushed == [] and prompt.asked == []
