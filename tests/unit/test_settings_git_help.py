"""The help text of `git.push` and `git.pr` says which commands ask and how (spec
2026-11-30-push-settings-gate R10, Design §H)."""

from __future__ import annotations

import pytest
from fr.settings.model import Git

ASKING = (
    "fr push",
    "fr pr create",
    "fr triage batch adopt",
    "closeout",
    "fr debt archive-pr",
    "fr ops gate",
    "fr tester gate",
)
PUSH_ONLY = ("fr placement move", "migrate-branch")
"""Push a branch but open no PR (l-docs-accuracy-r3): named under git.push only."""


def _text(name: str) -> str:
    return " ".join((Git.model_fields[name].description or "").split())


@pytest.mark.parametrize("name", ["push", "pr"])
def test_the_help_names_every_command_that_asks(name: str) -> None:
    text = _text(name)
    for command in ASKING:
        assert command in text, command


def test_the_placement_commands_ask_under_git_push_only() -> None:
    for command in PUSH_ONLY:
        assert command in _text("push"), command
        assert command not in _text("pr"), command


@pytest.mark.parametrize("name", ["push", "pr"])
def test_the_help_says_how_each_asks_and_what_the_driver_holds(name: str) -> None:
    """Review p3-r5: the driver still pushes its own lease and state ref, so the help says
    it pushes no branch and opens no PR there, never that it pushes nothing."""
    text = _text(name)
    assert "journal" in text and "terminal" in text
    assert "triage driver pushes no branch and opens no PR" in text
    assert "pushes nothing" not in text and "writes nothing" not in text


def test_the_push_help_does_not_say_configuration_changes_ask_under_it() -> None:
    """Review p3-r5: `fr.config.change` asks under git.pr only (`_approve`); its head
    branch is fr's own, so git.push never asks for it."""
    assert "configuration change" not in _text("push")
    assert "configuration changes" in _text("pr")


@pytest.mark.parametrize("name", ["push", "pr"])
def test_the_help_keeps_short_lines(name: str) -> None:
    for line in (Git.model_fields[name].description or "").splitlines():
        assert len(line) <= 88, line
