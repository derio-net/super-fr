"""`fr.capacity` is the engine: no console, no command layer, no triage, no runner package
(spec 2026-12-batch-host-capacity, Design)."""

from __future__ import annotations

import ast
from pathlib import Path

import fr.capacity

FORBIDDEN = (
    "typer",
    "rich",
    "fr.commands",
    "fr.triage",
    "fr_dispatch",
    "fr_herdr",
    "fr_cncd",
    "fr_claude_cloud",
)


def _imports(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
            names += [f"{node.module}.{a.name}" for a in node.names]
    return names


def test_no_capacity_module_imports_a_console_a_command_triage_or_a_runner() -> None:
    package = Path(fr.capacity.__file__).parent
    modules = sorted(package.glob("*.py"))
    assert len(modules) >= 6
    bad = [
        f"{m.name}: {name}"
        for m in modules
        for name in _imports(m)
        if any(name == f or name.startswith(f + ".") for f in FORBIDDEN)
    ]
    assert bad == []
