"""The check docs/epics.md tells an operator to run before recording text in an epic's
journal accepts only what the journal gives back unchanged (spec
2026-12-wayfinding-candidate R1), and names the line and the rule when it refuses.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from fr.journal.model import JournalEntry, appended_journal_text, parse_journal

pytestmark = pytest.mark.own_artifacts

GUIDE = Path(__file__).resolve().parents[2] / "docs" / "epics.md"


def _preflight(tmp_path: Path, body: bytes) -> subprocess.CompletedProcess[str]:
    opening = "python3 - \"$brief_file\" <<'PY'\n"
    script = GUIDE.read_text().split(opening, 1)[1].split("\nPY\n", 1)[0]
    brief = tmp_path / "brief"
    brief.write_bytes(body)
    return subprocess.run(
        [sys.executable, "-", str(brief)], input=script, capture_output=True, text=True
    )


def _entry(entry_id: str, body: str) -> JournalEntry:
    return JournalEntry(
        kind="discovery",
        scope="epic",
        id=entry_id,
        created="2026-12-22T10:00:00+00:00",
        title="Input",
        body=body,
    )


def _recorded(body: str) -> list[str]:
    text = appended_journal_text(None, "signal-routes", _entry("first", body))
    text = appended_journal_text(text, "signal-routes", _entry("second", "after"))
    return [e.body for e in parse_journal(text)]


@pytest.mark.parametrize(
    "body",
    [
        "one line",
        "first\n\nthird",
        "### a heading first\ntext",
        "  indented\n\ttabbed  ",
        "a quoted `<!-- fr:journal kind=decision -->` header",
    ],
)
def test_accepted_text_comes_back_unchanged(tmp_path: Path, body: str) -> None:
    result = _preflight(tmp_path, body.encode())
    assert result.returncode == 0, result.stderr
    assert _recorded(body) == [body, "after"]


@pytest.mark.parametrize(
    ("body", "line", "rule"),
    [
        ("", 1, "blank first or last line"),
        ("\nprivate", 1, "blank first or last line"),
        ("private\n", 2, "final newline"),
        ("private\n  ", 2, "blank first or last line"),
        ("ok\nprivate\r\nend", 2, "line break other than LF"),
        ("private\u2028end", 1, "line break other than LF"),
        ("ok\npriv\0ate", 2, "NUL character"),
        (
            "private\n<!-- fr:journal kind=decision scope=epic id=x created=2026-12-22 -->",
            2,
            "journal header",
        ),
    ],
)
def test_refusal_names_the_line_and_rule_not_the_text(
    tmp_path: Path, body: str, line: int, rule: str
) -> None:
    result = _preflight(tmp_path, body.encode())
    assert result.returncode == 1
    assert f"line {line} has" in result.stderr
    assert rule in result.stderr
    assert "priv" not in result.stderr
