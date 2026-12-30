"""The journal kind's 7 -> 8 hop (spec 2026-12-batch-premerge-ops-coverage, Artifact versions):
stamp-only, and a version-7 journal whose `op` entry already carries a binding line is refused,
left byte-identical, and reported by the validator."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import run_migrations
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.structure import validate_journal

OP = """<!-- fr:journal-schema=7 -->
# Journal: p

<!-- fr:journal kind=op scope=plan id=op-a-1 created=2026-12-30T10:00:00+00:00 -->
### op-a-1 · op · op a: proof

op: a
result: proof
attested_by: operator
"""


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    root = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    return root


def _journal(root: Path, text: str) -> Path:
    path = root / f"{ARTIFACT_ROOT}/journals/plans/p.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_a_journal_at_seven_is_only_stamped(repo: Path) -> None:
    path = _journal(repo, OP)
    report = run_migrations(repo, dry_run=False)
    assert report.ok, report.failed
    assert path.read_text() == OP.replace("journal-schema=7", "journal-schema=8", 1)


def test_an_op_entry_bound_under_the_old_stamp_is_refused_and_left_as_it_is(repo: Path) -> None:
    text = OP + "head: " + "a" * 40 + "\n"
    path = _journal(repo, text)
    report = run_migrations(repo, dry_run=False)
    assert any(f.path == path and "op-a-1" in f.error for f in report.failed), report.failed
    assert path.read_text() == text


def test_the_validator_names_a_bound_op_entry_under_an_old_stamp(tmp_path: Path) -> None:
    bound = tmp_path / "b.md"
    bound.write_text(OP + "text: abc\n")
    assert any("op-a-1" in p and "schema 8" in p for p in validate_journal(bound))
    current = tmp_path / "c.md"
    current.write_text((OP + "text: abc\n").replace("journal-schema=7", "journal-schema=8", 1))
    assert validate_journal(current) == []
