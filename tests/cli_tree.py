"""The `fr` command tree as the tests that walk it see it, and the tree they must see (#2354):
the generated list in `docs/reference/cli.md`, which `scripts/sync-readme.py --check` holds to
the code, plus the hidden commands that list leaves out. `fr.cli` loads a command group's module
when its entry is read, so a walker that missed an entry would see a smaller tree and pass over
less: each one asserts how many commands it saw."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import click

PAGE = Path(__file__).parent.parent / "docs" / "reference" / "cli.md"
HIDDEN = (
    "triage render",
    "triage backlog",
    "triage batches",
    "triage board",
    "triage batch defer",
    "triage batch requeue",
    "triage batch queue-retry",
)
"""The commands no help lists, so the page does not either."""
_LINE = re.compile(r"^(?P<indent> *)- `fr (?P<path>[^`]+)`", re.M)


@dataclass(frozen=True)
class Entry:
    path: str
    kind: str  # group | command
    hidden: bool


def pinned() -> list[Entry]:
    """Every listed path, depth first in listing order, then the hidden ones."""
    block = PAGE.read_text("utf-8").split("<!-- generated:cli-tree -->", 1)[1]
    listed = [m["path"] for m in _LINE.finditer(block.split("<!-- /generated:cli-tree -->", 1)[0])]
    groups = {path.rpartition(" ")[0] for path in listed}
    return [
        *(Entry(path, "group" if path in groups else "command", False) for path in listed),
        *(Entry(path, "command", True) for path in HIDDEN),
    ]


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
