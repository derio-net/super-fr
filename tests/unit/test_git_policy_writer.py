"""The remote-write gate (spec 2026-11-30-push-settings-gate R1, R2)."""

from __future__ import annotations

from typing import Any

import pytest
from fr.git_policy.writer import RemoteWrite, RemoteWriteGate, RemoteWriteRefused, Skipped
from fr.settings.model import Settings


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


def _settings(**git: Any) -> Settings:
    return Settings.model_validate({"schema": 3, "git": git} if git else {"schema": 3})


PUSH = RemoteWrite("push", "feat/x")
PR = RemoteWrite("pr", "feat/x")


def test_all_auto_asks_nothing() -> None:
    prompt = FakePrompt(terminal=False)
    gate = RemoteWriteGate.from_settings(_settings(), prompt)
    assert gate.approve([PUSH, PR]) is None
    assert prompt.asked == []


def test_ask_with_terminal_and_yes_asks_once() -> None:
    prompt = FakePrompt()
    gate = RemoteWriteGate.from_settings(_settings(push="ask"), prompt)
    assert gate.approve([PUSH]) is None
    assert len(prompt.asked) == 1
    assert "feat/x" in prompt.asked[0]
    assert "git.push: ask" in prompt.asked[0]
    assert gate.approve([RemoteWrite("push", "feat/y")]) is None
    assert len(prompt.asked) == 1


def test_a_declined_question_refuses_naming_the_setting() -> None:
    gate = RemoteWriteGate.from_settings(_settings(push="ask"), FakePrompt(answer=False))
    with pytest.raises(RemoteWriteRefused, match="git.push: ask"):
        gate.approve([PUSH])


def test_no_terminal_refuses_naming_setting_writes_and_terminal() -> None:
    prompt = FakePrompt(terminal=False)
    gate = RemoteWriteGate.from_settings(_settings(push="ask"), prompt)
    with pytest.raises(RemoteWriteRefused) as info:
        gate.approve([PUSH])
    message = str(info.value)
    assert "git.push: ask" in message
    assert "push branch feat/x to origin" in message
    assert "at a terminal" in message
    assert prompt.asked == []


def test_no_terminal_under_skip_returns_a_skip() -> None:
    prompt = FakePrompt(terminal=False)
    gate = RemoteWriteGate.from_settings(_settings(push="ask"), prompt, on_no_terminal="skip")
    result = gate.approve([PUSH])
    assert isinstance(result, Skipped)
    assert "git.push: ask" in result.reason
    assert prompt.asked == []


def test_only_the_asking_write_is_named() -> None:
    prompt = FakePrompt()
    gate = RemoteWriteGate.from_settings(_settings(pr="ask"), prompt)
    assert gate.approve([PUSH]) is None
    assert prompt.asked == []
    assert gate.approve([PR]) is None
    assert len(prompt.asked) == 1
    assert "open a PR from feat/x" in prompt.asked[0]
    assert "push branch" not in prompt.asked[0]
    assert "git.pr: ask" in prompt.asked[0]
    assert "git.push" not in prompt.asked[0]


def test_declared_writes_are_named_in_the_first_question() -> None:
    prompt = FakePrompt()
    gate = RemoteWriteGate.from_settings(_settings(push="ask", pr="ask"), prompt)
    assert gate.approve([PUSH], may=[PR]) is None
    assert "push branch feat/x to origin" in prompt.asked[0]
    assert "open a PR from feat/x" in prompt.asked[0]
    assert gate.approve([PR]) is None
    assert len(prompt.asked) == 1


def test_forced_ask_asks_under_auto_settings() -> None:
    prompt = FakePrompt()
    gate = RemoteWriteGate.from_settings(_settings(), prompt, force_ask=True)
    assert gate.approve([PUSH]) is None
    assert len(prompt.asked) == 1


def test_describe() -> None:
    assert PUSH.describe() == "push branch feat/x to origin"
    assert PR.describe() == "open a PR from feat/x"
