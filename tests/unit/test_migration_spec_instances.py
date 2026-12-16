"""The `spec` kind's 2 -> 3 hop: gate instances and environments in `## Verification`
(spec 2026-11-29-tester-gate-walker, Artifact versions). Stamp-only."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.artifacts import MIGRATIONS, run_migrations
from fr.artifacts.paths import ARTIFACT_ROOT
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
    path = tmp_path / f"{ARTIFACT_ROOT}/specs/x-design.md"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    return path


def test_the_spec_chain_reaches_three_hop_by_hop() -> None:
    assert ARTIFACT_KINDS["spec"].current_version == 4  # 3 -> 4: test_migration_gate_names.py
    chain = MIGRATIONS.chain("spec", 1)
    assert [(m.from_version, m.to_version) for m in chain] == [(1, 2), (2, 3), (3, 4)]


def test_a_version_two_spec_migrates_stamp_only(tmp_path: Path) -> None:
    path = _spec(tmp_path, V2)
    report = run_migrations(tmp_path, dry_run=False)
    assert report.ok, report.failed
    # and on through 3 -> 4, which finds no old gate name to rewrite
    assert path.read_text() == V2.replace("fr_schema: 2", "fr_schema: 4", 1)


def test_a_spec_stamped_two_may_not_carry_the_instance_grammar(tmp_path) -> None:
    """Review p1-r4: `fr validate artifacts` refuses it, as ops refuses `env:` at 2."""
    from fr.artifacts.structure import validate_spec

    body = (
        "# S\n\n## Verification\n\nstrategy: candidate\nenvironments: staging\n"
        "gate: tester@staging\n\n## Test Plan\n\n1. [tester@staging] Walk it.\n"
    )
    old = tmp_path / "old.md"
    old.write_text("---\nfr_schema: 2\n---\n" + body)
    problems = " ".join(validate_spec(old))
    assert "fr_schema: 3" in problems and "environments" in problems and "Test Plan tag" in problems
    new = tmp_path / "new.md"
    new.write_text("---\nfr_schema: 3\n---\n" + body)
    assert not any("fr_schema: 3" in p for p in validate_spec(new))
