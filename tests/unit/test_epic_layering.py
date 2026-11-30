"""`fr.epic` is the engine: no command layer, no console (spec 2026-11-29-epics-architect R26)."""

from __future__ import annotations

import ast
from pathlib import Path

import fr.epic

FORBIDDEN = ("typer", "rich.console", "fr.commands")


def _imports(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
            names += [f"{node.module}.{a.name}" for a in node.names]
    return names


def test_no_epic_module_imports_the_command_layer() -> None:
    package = Path(fr.epic.__file__).parent
    modules = sorted(package.glob("*.py"))
    assert len(modules) >= 8
    bad = [
        f"{m.name}: {name}"
        for m in modules
        for name in _imports(m)
        if any(name == f or name.startswith(f + ".") for f in FORBIDDEN)
    ]
    assert bad == []
