"""`fr_dispatch.registry.runner_facts` reads a runner off its registered class, never building
it (spec 2026-12-batch-station-bindings R10)."""

from __future__ import annotations

from typing import Any

import pytest
from fr.harness.model import HARNESSES
from fr_dispatch import registry
from fr_dispatch.registry import RunnerLoadError, runner_facts


@pytest.mark.parametrize("name", ["herdr", "herdr-core", "claude-cloud"])
def test_the_session_runners_can_message_and_name_fr_harness_ids(name: str) -> None:
    facts = runner_facts(name)
    assert facts.name == name and facts.messenger
    assert facts.harnesses and facts.harnesses <= set(HARNESSES), facts.harnesses
    assert "claude-code" in facts.harnesses and "claude" not in facts.harnesses
    assert {"git", "tests", "scm"} <= facts.capabilities


def test_cncd_cannot_message_a_session() -> None:
    facts = runner_facts("cncd")
    assert not facts.messenger and facts.harnesses is None and "git" in facts.capabilities


class _Entry:
    def __init__(self, load: Any) -> None:
        self._load = load

    def load(self) -> Any:
        return self._load()


class _Unbuildable:
    capabilities = frozenset({"git"})

    def __init__(self) -> None:
        raise AssertionError("built")

    @classmethod
    def from_env(cls) -> _Unbuildable:
        raise AssertionError("built from the environment")

    def message(self, item: object, text: str) -> None: ...


class _Property:
    @property
    def capabilities(self) -> frozenset[str]:
        return frozenset({"git"})


class _InstanceSet:
    def __init__(self) -> None:
        self.capabilities = frozenset({"git"})


def _broken() -> Any:
    raise ImportError("no module named fr_gone")


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> None:
    entries = {
        "unbuildable": _Entry(lambda: _Unbuildable),
        "broken": _Entry(_broken),
        "property": _Entry(lambda: _Property),
        "instance-set": _Entry(lambda: _InstanceSet),
    }
    monkeypatch.setattr(registry, "available_runners", lambda: entries)


@pytest.mark.usefixtures("fake")
def test_a_class_that_cannot_be_built_still_answers() -> None:
    facts = runner_facts("unbuildable")
    assert facts.messenger and facts.capabilities == {"git"} and facts.harnesses is None


@pytest.mark.usefixtures("fake")
@pytest.mark.parametrize(
    ("name", "needle"),
    [
        ("nobody", "not installed"),
        ("broken", "fr_gone"),
        ("property", "`capabilities` is not a set declared on the class"),
        ("instance-set", "declares no class-level `capabilities`"),
    ],
)
def test_a_runner_that_cannot_be_read_is_a_load_error(name: str, needle: str) -> None:
    with pytest.raises(RunnerLoadError, match=needle):
        runner_facts(name)
