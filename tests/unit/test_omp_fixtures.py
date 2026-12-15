"""omp fixtures are captures, never constructions (spec 2026-12-15-omp-harness §H).

Every fixture file under ``tests/fixtures/omp`` and ``tests/fixtures/herdr/omp`` is listed
in the README beside it with the omp version, the date and the command that captured it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
_ROOTS = [_FIXTURES / "omp", _FIXTURES / "herdr" / "omp"]
_VERSION = re.compile(r"^\d+\.\d+\.\d+$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _readme_rows(root: Path) -> dict[str, tuple[str, str, str]]:
    """Map a fixture's relative path to (version, date, command) from the README table."""
    readme = root / "README.md"
    assert readme.is_file(), f"{readme} is missing: the fixtures there are uncatalogued"
    rows: dict[str, tuple[str, str, str]] = {}
    for line in readme.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0].startswith("`") and cells[0].endswith("`"):
            rows[cells[0].strip("`")] = (cells[1], cells[2], "|".join(cells[3:]).strip())
    return rows


def _fixture_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file() and p.name != "README.md")


@pytest.mark.parametrize("root", _ROOTS, ids=lambda p: str(p.relative_to(_FIXTURES)))
def test_every_fixture_is_catalogued_with_version_date_and_command(root: Path) -> None:
    rows = _readme_rows(root)
    files = _fixture_files(root)
    assert files, f"{root} holds no fixture"
    for path in files:
        rel = path.relative_to(root).as_posix()
        assert rel in rows, f"{rel} is not listed in {root}/README.md"
        version, date, command = rows[rel]
        assert _VERSION.match(version), f"{rel}: version {version!r}"
        assert _DATE.match(date), f"{rel}: date {date!r}"
        assert command, f"{rel}: no capture command"
    for rel in rows:
        assert (root / rel).is_file(), f"README lists {rel}, which does not exist"


def test_the_write_tool_call_fixture_is_a_real_capture() -> None:
    event = json.loads((_FIXTURES / "omp" / "tool_call" / "write.json").read_text())
    assert event["toolName"] == "write"
    assert event["input"]["path"]
    assert "content" in event["input"]
