# ruff: noqa: F811 - the adopt tests' fixtures are imported by name and requested as arguments
"""`fr triage batch adopt` passes its publish and PR creation through the remote-write
gate (spec 2026-11-30-push-settings-gate R5, Design §C). The adopt tests' fakes; the
settings loader and the terminal are faked, so nothing reaches a real repo or tty."""

from __future__ import annotations

from typing import Any

import pytest
from fr.settings.model import Settings

from tests.unit.test_placement_move_push_gate import FakePrompt
from tests.unit.test_triage_batch_adopt import (  # noqa: F401 - fixtures, by name
    NEW,
    _adopt,
    _args,
    _isolate_models_config,
    checkout,
    gh,
    old_pr,
    rename,
    runner,
    world,
)


class _Eff:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings


def _git(monkeypatch: pytest.MonkeyPatch, prompt: FakePrompt, **git: Any) -> None:
    import fr.ops.apply as apply_mod
    import fr.settings as settings_mod

    value = Settings.model_validate({"schema": 3, "git": git} if git else {"schema": 3})
    monkeypatch.setattr(settings_mod, "load_settings", lambda _root: _Eff(value))
    monkeypatch.setattr(apply_mod, "TtyPrompt", lambda: prompt)


def _created(gh: Any) -> list[Any]:
    return [kw for n, kw in gh.calls if n == "create_pr"]


def test_ask_with_no_terminal_refuses_before_the_publish_and_the_pr(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, runner, checkout, rename = world
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt, push="ask")
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 2, out
    text = " ".join(out.split())
    assert "git.push: ask" in text and "at a terminal" in text
    assert checkout.published == [] and _created(gh) == []
    assert all(dry for _, _, dry in rename.calls)  # nothing written before the refusal
    assert runner.adopted == [] and prompt.asked == []


def test_ask_with_a_terminal_asks_once_naming_the_publish_and_the_pr(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, _runner, checkout, _rename = world
    prompt = FakePrompt(terminal=True, answer=True)
    _git(monkeypatch, prompt, push="ask", pr="ask")
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    (question,) = prompt.asked
    assert f"push branch {NEW} to origin" in question and f"open a PR from {NEW}" in question
    assert "git.push: ask" in question and "git.pr: ask" in question
    assert checkout.published == [NEW] and len(_created(gh)) == 1


def test_a_declined_question_writes_nothing(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, _runner, checkout, _rename = world
    prompt = FakePrompt(terminal=True, answer=False)
    _git(monkeypatch, prompt, push="ask")
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 2, out
    assert "declined" in out
    assert checkout.published == [] and _created(gh) == []


def test_auto_asks_nothing_and_adopts_as_before(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, _runner, checkout, _rename = world
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert prompt.asked == [] and "asks first" not in out
    assert checkout.published == [NEW] and len(_created(gh)) == 1


def test_the_preview_says_which_writes_would_ask(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, _runner, checkout, _rename = world
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt, push="ask", pr="ask")
    code, out = _adopt(tmp_path, *_args())
    assert code == 0, out
    assert "asks first: git.push: ask" in out and "asks first: git.pr: ask" in out
    assert prompt.asked == [] and checkout.published == [] and _created(gh) == []


def test_the_preview_under_auto_names_no_ask(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, *_ = world
    _git(monkeypatch, FakePrompt(terminal=False))
    code, out = _adopt(tmp_path, *_args())
    assert code == 0, out
    assert "asks first" not in out
