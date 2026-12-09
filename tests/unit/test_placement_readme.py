"""The README at the top of the placement branch (spec 2026-12-09-epics-off-repo R15):
every `fr` command it names is a registered command, and it names the layout and what
"done" means there."""

from __future__ import annotations

import re

import click
import typer
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.placement.readme import README_TEXT

_NAMED = re.compile(r"`fr ([a-z][a-z -]*?)(?: <[^`]*>)?`")


def _registered(group: click.Group, words: list[str]) -> bool:
    """Whether *words* walk *group* down to a command (the rest, placeholders, ignored)."""
    command: click.Command = group
    for word in words:
        if not isinstance(command, click.Group):
            return False
        sub = command.commands.get(word)
        if sub is None:
            return False
        command = sub
    return not isinstance(command, click.Group) or bool(command.invoke_without_command)


def test_every_command_the_readme_names_is_registered() -> None:
    root = typer.main.get_command(app)
    assert isinstance(root, click.Group)
    named = [m.group(1).split() for m in _NAMED.finditer(README_TEXT)]
    assert len(named) >= 5, named
    missing = [" ".join(w) for w in named if not _registered(root, w)]
    assert not missing, missing


def test_the_readme_names_the_layout_and_what_done_means() -> None:
    for needle in ("features/", "ledger/", "epics/", "closeout: true", "closed.yaml"):
        assert needle in README_TEXT, needle
    assert ARTIFACT_ROOT not in README_TEXT
    assert README_TEXT.endswith("\n")
