"""`fr.spec_table`'s cross-module names are public (#1732)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

SRC = Path(__file__).resolve().parents[2] / "packages" / "fr" / "src" / "fr"


def _offences(path: Path) -> list[str]:
    out: list[str] = []
    for node in ast.walk(ast.parse(path.read_text())):
        if (
            isinstance(node, ast.ImportFrom)
            and (node.module or "").rsplit(".", 1)[-1] == "spec_table"
        ):
            out += [
                f"{path.name}:{node.lineno} imports {a.name}"
                for a in node.names
                if a.name.startswith("_")
            ]
        if (
            isinstance(node, ast.Attribute)
            and node.attr.startswith("_")
            and isinstance(node.value, ast.Name)
            and node.value.id == "spec_table"
        ):
            out.append(f"{path.name}:{node.lineno} reads spec_table.{node.attr}")
    return out


def test_no_module_reaches_a_private_name_of_spec_table() -> None:
    found = [
        o for p in sorted(SRC.rglob("*.py")) if p.name != "spec_table.py" for o in _offences(p)
    ]
    assert found == []


def test_the_shared_names_are_importable() -> None:
    from fr.spec_table import (  # noqa: F401
        SPEC_TABLE_HEADER_RE,
        append_spec_row,
        ensure_section_text,
        validate_spec_section,
    )
