"""The help text of `git.push` and `git.pr` says which commands ask and how (spec
2026-11-30-push-settings-gate R10, Design §H)."""

from __future__ import annotations

import pytest
from fr.settings.model import Git

ASKING = (
    "fr push",
    "fr pr create",
    "fr placement move",
    "migrate-branch",
    "fr triage batch adopt",
    "closeout",
    "fr debt archive-pr",
    "fr ops gate",
    "fr tester gate",
)


def _text(name: str) -> str:
    return " ".join((Git.model_fields[name].description or "").split())


@pytest.mark.parametrize("name", ["push", "pr"])
def test_the_help_names_every_command_that_asks(name: str) -> None:
    text = _text(name)
    for command in ASKING:
        assert command in text, command


@pytest.mark.parametrize("name", ["push", "pr"])
def test_the_help_says_how_each_asks_and_that_the_driver_writes_nothing(name: str) -> None:
    text = _text(name)
    assert "journal" in text and "terminal" in text
    assert "triage driver writes nothing" in text


@pytest.mark.parametrize("name", ["push", "pr"])
def test_the_help_keeps_short_lines(name: str) -> None:
    for line in (Git.model_fields[name].description or "").splitlines():
        assert len(line) <= 88, line
