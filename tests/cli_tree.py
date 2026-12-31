"""The `fr` command tree as the tests that walk it see it, and the tree pinned in
`tests/fixtures/cli/command_tree.tsv` (#2354). `fr.cli` loads a command group's module when
its entry is read, so a walker that missed an entry would see a smaller tree and pass over
less: each one asserts how many commands it saw."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import click

FIXTURE = Path(__file__).parent / "fixtures" / "cli" / "command_tree.tsv"


@dataclass(frozen=True)
class Entry:
    path: str
    kind: str  # group | command
    hidden: bool


def pinned() -> list[Entry]:
    """Every path of the tree, depth first in listing order."""
    found = []
    for line in FIXTURE.read_text().splitlines():
        if line and not line.startswith("#"):
            path, kind, shown = line.split("\t")
            found.append(Entry(path, kind, shown == "hidden"))
    return found


def walk(
    cmd: click.Command, path: tuple[str, ...] = ()
) -> Iterator[tuple[tuple[str, ...], click.Command]]:
    """*cmd* and everything below it, depth first in the order its groups list them."""
    yield path, cmd
    if isinstance(cmd, click.Group):
        for name in cmd.list_commands(click.Context(cmd)):
            sub = cmd.get_command(click.Context(cmd), name)
            assert sub is not None, (*path, name)
            yield from walk(sub, (*path, name))


def seen(root: click.Command) -> list[Entry]:
    """The tree below *root* in the fixture's terms."""
    return [
        Entry(" ".join(path), "group" if isinstance(cmd, click.Group) else "command", cmd.hidden)
        for path, cmd in walk(root)
        if path
    ]
