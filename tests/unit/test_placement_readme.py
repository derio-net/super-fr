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
    for needle in ("features/", "after-merge/", "epics/", "closeout: true", "closed.yaml"):
        assert needle in README_TEXT, needle
    assert ARTIFACT_ROOT not in README_TEXT
    assert README_TEXT.endswith("\n")


def test_each_directory_of_the_tree_is_explained_in_plain_words() -> None:
    """The README is for someone who does not use fr: every directory a feature or the branch
    holds is named and explained, and so are the three commands that show the state."""
    from fr.artifacts import clean_layout, layout

    for name in layout.README_DIRECTORIES:
        assert f"`{name}" in README_TEXT or f"`{name.rstrip('/')}" in README_TEXT, name
    # the directories fr's own layout says a feature holds, none left unexplained
    for folder in sorted(set(clean_layout._FOLDERS.values())):
        assert f"`{folder}/`" in README_TEXT, folder
    assert f"`{clean_layout.AFTER}/`" in README_TEXT
    for command in ("fr status", "fr spec status", "fr debt", "fr spec show"):
        assert f"`{command}" in README_TEXT, command
    for jargon in ("ledger", "placement", "frozen_commits"):
        assert jargon not in README_TEXT, jargon
