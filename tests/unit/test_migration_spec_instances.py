"""The `spec` kind's 2 -> 3 hop: gate instances and environments in `## Verification`
(spec 2026-11-29-tester-gate-walker, Artifact versions). Stamp-only."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.artifacts import MIGRATIONS, run_migrations
from fr.artifacts.registry import ARTIFACT_KINDS

V2 = """---
fr_schema: 2
---
# X

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | one |

## Verification

strategy: none
"""


def _spec(tmp_path: Path, text: str) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    path = tmp_path / "docs/superpowers/specs/x-design.md"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    return path


def test_the_spec_chain_reaches_three_hop_by_hop() -> None:
    assert ARTIFACT_KINDS["spec"].current_version == 3
    chain = MIGRATIONS.chain("spec", 1)
    assert [(m.from_version, m.to_version) for m in chain] == [(1, 2), (2, 3)]


def test_a_version_two_spec_migrates_stamp_only(tmp_path: Path) -> None:
    path = _spec(tmp_path, V2)
    report = run_migrations(tmp_path, dry_run=False)
    assert report.ok, report.failed
    assert path.read_text() == V2.replace("fr_schema: 2", "fr_schema: 3", 1)
