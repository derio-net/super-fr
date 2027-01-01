"""Every module of `fr.commands` imports on its own (super-fr#2184, spec
2026-12-batch-triage-board-fixes R8).

Each module is imported in a fresh interpreter, so no module the test process
already loaded can hide an import cycle. The list is read from disk, so a module
added later is held by the same test.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import click
import fr.commands
import pytest
import typer.main

_COMMANDS_DIR = Path(fr.commands.__file__).parent
_MODULES = sorted(p.stem for p in _COMMANDS_DIR.glob("*.py") if p.stem != "__init__")


@pytest.mark.parametrize("name", _MODULES)
def test_command_module_imports_alone(name: str) -> None:
    proc = subprocess.run(
        [sys.executable, "-P", "-c", f"import fr.commands.{name}"],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert proc.returncode == 0, f"import fr.commands.{name} failed:\n{proc.stderr}"


# The command tree of `fr triage` as registered before the registration moved out of
# `triage_cmd` (every group, and the commands under it).
_TRIAGE_TREE: dict[str, set[str]] = {
    "triage": {
        "admit", "architecture", "backlog", "batch", "batches", "board", "check", "claim",
        "clean-labels", "collect", "drive", "history", "issue", "lease", "operations", "origins",
        "overview",
        "queue",
        "reconcile-closeout", "render", "scope", "state",
    },
    "triage batch": {
        "adopt", "cancel", "create", "defer", "dispatch", "drive", "edit", "focus", "list",
        "merge", "queue-retry", "replace", "requeue", "suggest", "waive",
    },
    "triage architecture": {"render"},
    "triage scope": {"retire", "show"},
    "triage claim": {"list", "release", "sync", "take"},
    "triage lease": {"show", "take"},
    "triage drive": {"failures", "log", "pass", "record", "status"},
    "triage history": {"render"},
    "triage issue": {"show"},
    "triage origins": {"check", "collect", "render"},
    "triage queue": {"add", "list", "release", "remove", "retry"},
    "triage state": {"export", "fetch", "import", "push"},
}  # fmt: skip


def _groups(prefix: str, group: click.Group) -> dict[str, set[str]]:
    found = {prefix: set(group.commands)}
    for name, sub in group.commands.items():
        if isinstance(sub, click.Group):
            found |= _groups(f"{prefix} {name}", sub)
    return found


def test_triage_command_tree_keeps_every_command() -> None:
    from fr.cli import app

    root = typer.main.get_command(app)
    assert isinstance(root, click.Group)
    triage = root.commands["triage"]
    assert isinstance(triage, click.Group)
    assert _groups("triage", triage) == _TRIAGE_TREE
