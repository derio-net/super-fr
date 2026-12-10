"""The one lenient journal reader, `fr.journal.journal_entries` / `entries_at` (#1727)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.journal import entries_at, journal_entries, journal_path, serialize_entry
from fr.journal.model import JournalEntry

pytestmark = pytest.mark.own_artifacts

SRC = Path(__file__).resolve().parents[2] / "packages" / "fr" / "src" / "fr"


def _write(repo: Path, rel: str, entries: list[JournalEntry]) -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(serialize_entry(e) for e in entries))
    return path


def _entry(eid: str = "d1") -> JournalEntry:
    return JournalEntry(
        id=eid, kind="decision", scope="plan", created="2026-12-02T00:00:00Z", title="t", body="b"
    )


def test_an_active_journal_is_read(tmp_path: Path) -> None:
    p = journal_path(tmp_path, "plan", "s")
    p.parent.mkdir(parents=True)
    p.write_text(serialize_entry(_entry()))
    assert [e.id for e in journal_entries(tmp_path, "plan", "s")] == ["d1"]


def test_an_archived_journal_is_read_when_no_active_one_exists(tmp_path: Path) -> None:
    _write(tmp_path, f"{ARTIFACT_ROOT}/implemented/journals/plans/s.md", [_entry("a1")])
    assert [e.id for e in journal_entries(tmp_path, "plan", "s")] == ["a1"]


def test_a_missing_journal_is_empty(tmp_path: Path) -> None:
    assert journal_entries(tmp_path, "plan", "nope") == []
    assert entries_at(tmp_path / "missing.md") == []


def test_an_unparseable_journal_is_empty(tmp_path: Path) -> None:
    p = journal_path(tmp_path, "plan", "s")
    p.parent.mkdir(parents=True)
    p.write_text(
        "<!-- fr:journal id= broken -->\nnot a journal\n<!-- fr:journal id=x kind=decision"
    )
    assert journal_entries(tmp_path, "plan", "s") == []
    assert entries_at(p) == []


def test_an_unreadable_journal_is_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = journal_path(tmp_path, "plan", "s")
    p.parent.mkdir(parents=True)
    p.write_text(serialize_entry(_entry()))
    real = Path.read_text

    def boom(self: Path, *a: object, **k: object) -> str:
        if self == p:
            raise PermissionError("no")
        return real(self, *a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", boom)
    assert journal_entries(tmp_path, "plan", "s") == []
    assert entries_at(p) == []


def test_entries_at_reads_a_path_directly(tmp_path: Path) -> None:
    p = _write(tmp_path, "j.md", [_entry("z9")])
    assert [e.id for e in entries_at(p)] == ["z9"]


@pytest.mark.parametrize(
    ("rel", "name"),
    [
        ("plan_review/journal.py", "journal_entries"),
        ("archive_followups.py", "_entries"),
        ("ops/holds.py", "_journal_entries"),
        ("ops/evidence.py", "_entries"),
    ],
)
def test_no_second_lenient_reader_is_defined(rel: str, name: str) -> None:
    tree = ast.parse((SRC / rel).read_text())
    defined = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert name not in defined
