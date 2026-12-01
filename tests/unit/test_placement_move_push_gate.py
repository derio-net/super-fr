"""`fr placement move` gates its product pushes (spec 2026-11-30-push-settings-gate R3).

The copy-back and removal branches pass the remote-write gate; quiet's own `fr` and
`fr-config` pushes never consult it. A move touching stealth asks whatever the settings
say. Local sandboxes only: nothing reaches a network or a forge.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.git_policy import product, writer
from fr.placement import move
from fr.settings.model import Settings

from tests.unit.settings_repo import land_on_main
from tests.unit.test_placement_move import _home, _run, repo_with_artifacts  # noqa: F401


class FakePrompt:
    def __init__(self, *, terminal: bool = True, answer: bool = True) -> None:
        self.terminal = terminal
        self.answer = answer
        self.asked: list[str] = []

    def has_terminal(self) -> bool:
        return self.terminal

    def confirm(self, text: str) -> bool:
        self.asked.append(text)
        return self.answer


class _Eff:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings


def _settings(monkeypatch: pytest.MonkeyPatch, **git: Any) -> list[int]:
    """Patch the settings loader; returns a call counter."""
    import fr.settings as settings_mod

    calls = [0]
    value = Settings.model_validate({"schema": 3, "git": git} if git else {"schema": 3})

    def load(_root: Path) -> _Eff:
        calls[0] += 1
        return _Eff(value)

    monkeypatch.setattr(settings_mod, "load_settings", load)
    return calls


def _prompt(monkeypatch: pytest.MonkeyPatch, prompt: FakePrompt) -> FakePrompt:
    monkeypatch.setattr(move, "_prompt", lambda: prompt)
    return prompt


def _pushes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    pushed: list[str] = []
    monkeypatch.setattr(
        product, "push_product_branch", lambda _r, _remote, branch, **_kw: pushed.append(branch)
    )
    return pushed


def _ctx(tmp_path: Path, *, source: str = "repo", to: str = "quiet") -> move.Ctx:
    return move.Ctx(tmp_path, to, source, {}, lambda _line: None)


def test_ask_with_no_terminal_refuses_before_the_push(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, push="ask")
    prompt = _prompt(monkeypatch, FakePrompt(terminal=False))
    pushed = _pushes(monkeypatch)
    with pytest.raises(move.MoveError) as info:
        move._push_branch(tmp_path, "chore/fr-placement-move-to-quiet", _ctx(tmp_path))
    message = str(info.value)
    assert "stopped before pushing chore/fr-placement-move-to-quiet" in message
    assert "git.push: ask" in message
    assert "re-run `fr placement move --to quiet` at a terminal" in message
    assert pushed == [] and prompt.asked == []


@pytest.mark.parametrize("branch", ["fr", "fr-config"])
def test_quiet_branches_never_consult_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, branch: str
) -> None:
    seen: list[str] = []
    monkeypatch.setattr(move, "_push_fr_branch", lambda _r, b: seen.append(b))

    def boom(_ctx: Any) -> Any:
        raise AssertionError("the gate was consulted")

    monkeypatch.setattr(move, "_move_gate", boom)
    move._push_branch(tmp_path, branch)
    move._push_branch(tmp_path, branch, _ctx(tmp_path))
    assert seen == [branch, branch]


def test_auto_pushes_with_no_question(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _settings(monkeypatch)
    prompt = _prompt(monkeypatch, FakePrompt(terminal=False))
    pushed = _pushes(monkeypatch)
    move._push_branch(tmp_path, "chore/x", _ctx(tmp_path))
    assert pushed == ["chore/x"] and prompt.asked == []


@pytest.mark.parametrize(("source", "to"), [("repo", "stealth"), ("stealth", "repo")])
def test_stealth_at_either_end_asks_under_auto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str, to: str
) -> None:
    _settings(monkeypatch)
    prompt = _prompt(monkeypatch, FakePrompt())
    pushed = _pushes(monkeypatch)
    move._push_branch(tmp_path, "chore/x", _ctx(tmp_path, source=source, to=to))
    assert pushed == ["chore/x"] and len(prompt.asked) == 1
    assert "git.push: ask" in prompt.asked[0]


def test_one_yes_covers_every_product_push_of_one_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _settings(monkeypatch, push="ask")
    prompt = _prompt(monkeypatch, FakePrompt())
    pushed = _pushes(monkeypatch)
    ctx = _ctx(tmp_path, source="quiet", to="repo")
    move._push_branch(tmp_path, move.COPY_BRANCH, ctx)
    move._push_branch(tmp_path, "chore/fr-placement-move-to-repo-2", ctx)
    assert len(pushed) == 2 and len(prompt.asked) == 1 and calls == [1]


def test_a_move_reads_the_settings_once_and_resumes_after_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = repo_with_artifacts(tmp_path)
    land_on_main(root, "schema: 3\ngit:\n  push: ask\n")
    built: list[int] = []
    real = writer.gate_for

    def counted(*a: Any, **kw: Any) -> Any:
        built.append(1)
        return real(*a, **kw)

    monkeypatch.setattr(writer, "gate_for", counted)
    _prompt(monkeypatch, FakePrompt(terminal=False))
    with pytest.raises(move.MoveError, match="at a terminal"):
        _run(root, "quiet")
    assert built == [1]
    assert move.state_path(root).is_file()  # resumable

    # The re-run is a new invocation: it reads the settings once more, at its own start.
    # The refusal came at the removal, after the switch, so they are quiet's now.
    _prompt(monkeypatch, FakePrompt())
    out = "\n".join(_run(root, "quiet"))
    assert "resuming the move to quiet" in out
    assert "moved to placement quiet" in out
    assert built == [1, 1]
