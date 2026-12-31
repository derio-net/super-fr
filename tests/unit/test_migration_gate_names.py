"""`fr migrate artifacts` rewrites the old gate name `devops` to `ops-post` in every live
carrier (spec 2026-12-09-gates-and-queue R29b, R57): a spec's `gate:` lines and Test Plan
tags (spec 3 -> 4), a journal's `gate=` tokens and its exit baseline (journal 5 -> 6), and
a repo strategy manifest's `gate:` (a `Repair`: the `verification-config` kind is stamped
by its location). Every other byte stays; an archived artifact is never touched."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import MIGRATIONS, run_migrations
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS
from fr.artifacts.runner import migrate_text

SPEC_V3 = """---
fr_schema: 3
---
# X

A devops gate used to hold the close-out; this prose keeps its word.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | one |

## Verification

strategy: candidate
environments: staging, prod
gate: devops
gate: row-a=devops@prod
gate: row-b=tester

```
gate: devops
```

## Test Plan

1. [devops] Apply the op.
2. [devops@staging] Walk staging.
3. [tester] Walk it.
4. Not a tag: [devops] in the middle.
"""

SPEC_V4 = (
    SPEC_V3.replace("fr_schema: 3", "fr_schema: 4", 1)
    .replace("gate: devops\ngate: row-a=devops@prod", "gate: ops-post\ngate: row-a=ops-post@prod")
    .replace("1. [devops] Apply", "1. [ops-post] Apply")
    .replace("2. [devops@staging]", "2. [ops-post@staging]")
)

BASELINE = """The exit when spec-review resolved.

```yaml
row_gates:
  row-a: devops@prod
  row-b: tester
row_kinds:
  row-a: live
  row-b: live
run_gate: devops
run_kind: live
```
"""

JOURNAL_V5 = f"""<!-- fr:journal-schema=5 -->
# Journal: x

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-01T00:00:00+00:00 -->
### exit-baseline · decision · the exit

{BASELINE}
<!-- fr:journal kind=decision scope=spec id=d1 created=2026-12-01T00:00:00+00:00 gate=devops -->
### d1 · decision · the devops gate owns this

The devops gate owns it; `run_gate: devops` in prose stays.
"""

JOURNAL_V6 = (
    JOURNAL_V5.replace("journal-schema=5", "journal-schema=6", 1)
    .replace("  row-a: devops@prod", "  row-a: ops-post@prod")
    .replace("run_gate: devops\nrun_kind", "run_gate: ops-post\nrun_kind")
    .replace(" gate=devops -->", " gate=ops-post -->")
)
JOURNAL_CURRENT = JOURNAL_V6.replace("journal-schema=6", "journal-schema=8", 1)
"""What the whole chain leaves: the 6 -> 7 and 7 -> 8 hops only move the stamp."""

STRATEGY = """verification: mine
schema: 2
description: Mine.
when: post-merge
driver: operator
install: null
scenario: null
source: none
gate: devops
notes: the devops team walks it.
"""


def _repo(root: Path) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    return root


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _spec(root: Path, text: str, name: str = "x-design.md", archived: bool = False) -> Path:
    where = "implemented/specs" if archived else "specs"
    return _write(root, f"{ARTIFACT_ROOT}/{where}/{name}", text)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return _repo(tmp_path / "repo")


def test_the_spec_chain_reaches_four_hop_by_hop() -> None:
    assert ARTIFACT_KINDS["spec"].current_version == 4
    chain = MIGRATIONS.chain("spec", 1)
    assert [(m.from_version, m.to_version) for m in chain] == [(1, 2), (2, 3), (3, 4)]
    assert chain[-1].fn.__module__ == "fr.artifacts.gate_names"


def test_the_journal_chain_from_one_reaches_eight_hop_by_hop() -> None:
    assert ARTIFACT_KINDS["journal"].current_version == 8
    chain = MIGRATIONS.chain("journal", 1)
    assert [(m.from_version, m.to_version) for m in chain] == [
        (1, 2),
        (2, 3),
        (3, 4),
        (4, 5),
        (5, 6),
        (6, 7),
        (7, 8),
    ]
    assert chain[-3].fn.__module__ == "fr.artifacts.gate_names"
    assert chain[-2].fn.__module__ == "fr.artifacts.journal_same_as"
    assert chain[-1].fn.__module__ == "fr.artifacts.journal_op_binding"


def test_the_spec_hop_rewrites_gate_lines_and_tags_and_nothing_else(repo: Path) -> None:
    path = _spec(repo, SPEC_V3)
    report = run_migrations(repo, dry_run=False)
    assert report.ok, report.failed
    assert path.read_text() == SPEC_V4


def test_a_spec_already_in_the_new_form_is_only_stamped(repo: Path) -> None:
    new_form = SPEC_V4.replace("fr_schema: 4", "fr_schema: 3", 1)
    path = _spec(repo, new_form)
    report = run_migrations(repo, dry_run=False)
    assert report.ok, report.failed
    assert path.read_text() == SPEC_V4


def test_a_spec_with_a_long_environment_is_refused_by_name_and_the_rest_migrate(
    repo: Path,
) -> None:
    long_env = "e" + "x" * 29  # 30 characters: read, never written
    bad_text = SPEC_V3.replace("environments: staging, prod", f"environments: staging, {long_env}")
    bad = _spec(repo, bad_text, name="bad-design.md")
    good = _spec(repo, SPEC_V3)
    report = run_migrations(repo, dry_run=False)
    assert good.read_text() == SPEC_V4
    assert bad.read_text() == bad_text
    failed = [f for f in report.failed if f.path == bad]
    assert failed, report.failed
    assert long_env in failed[0].error


def test_an_archived_spec_and_journal_are_never_touched(repo: Path) -> None:
    spec = _spec(repo, SPEC_V3, archived=True)
    journal = _write(repo, f"{ARTIFACT_ROOT}/implemented/journals/specs/x.md", JOURNAL_V5)
    run_migrations(repo, dry_run=False)
    assert spec.read_text() == SPEC_V3
    assert journal.read_text() == JOURNAL_V5


def test_the_journal_hop_rewrites_tokens_and_the_baseline_and_nothing_else(repo: Path) -> None:
    path = _write(repo, f"{ARTIFACT_ROOT}/journals/specs/x.md", JOURNAL_V5)
    report = run_migrations(repo, dry_run=False)
    assert report.ok, report.failed
    assert path.read_text() == JOURNAL_CURRENT


def test_a_journal_already_in_the_new_form_is_only_stamped(repo: Path) -> None:
    path = _write(
        repo,
        f"{ARTIFACT_ROOT}/journals/specs/x.md",
        JOURNAL_V6.replace("journal-schema=6", "journal-schema=5", 1),
    )
    report = run_migrations(repo, dry_run=False)
    assert report.ok, report.failed
    assert path.read_text() == JOURNAL_CURRENT


def test_a_strategy_manifest_is_repaired_without_a_stamp(repo: Path) -> None:
    path = _write(repo, ".fr/verifications/mine.yaml", STRATEGY)
    report = run_migrations(repo, dry_run=False)
    assert report.ok, report.failed
    assert path.read_text() == STRATEGY.replace("gate: devops\n", "gate: ops-post\n")
    assert run_migrations(repo, dry_run=True).applied == ()


def test_the_strategy_repair_applies_only_to_a_devops_gate_line(tmp_path: Path) -> None:
    from fr.artifacts.gate_names import strategy_has_old_gate

    assert strategy_has_old_gate(_write(tmp_path, "a.yaml", STRATEGY))
    quoted = _write(tmp_path, "b.yaml", STRATEGY.replace("gate: devops", "gate: 'devops'"))
    assert strategy_has_old_gate(quoted)
    assert not strategy_has_old_gate(
        _write(tmp_path, "c.yaml", STRATEGY.replace("gate: devops", "gate: ops-post"))
    )


def test_both_hops_run_in_memory_for_a_frozen_root() -> None:
    assert migrate_text("spec", SPEC_V3, suffix=".md") == SPEC_V4
    assert migrate_text("journal", JOURNAL_V5, suffix=".md") == JOURNAL_CURRENT


def test_the_validators_refuse_the_old_name_at_the_new_stamp(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_journal, validate_spec

    old_spec = _write(tmp_path, "s.md", SPEC_V3.replace("fr_schema: 3", "fr_schema: 4", 1))
    problems = " ".join(validate_spec(old_spec))
    assert "devops" in problems and "ops-post" in problems
    assert not any("devops" in p for p in validate_spec(_write(tmp_path, "n.md", SPEC_V4)))
    at_three = _write(tmp_path, "t.md", SPEC_V3)
    assert not any("devops" in p for p in validate_spec(at_three))

    old_journal = _write(
        tmp_path, "j.md", JOURNAL_V5.replace("journal-schema=5", "journal-schema=6", 1)
    )
    problems = " ".join(validate_journal(old_journal))
    assert "devops" in problems and "d1" in problems and "exit-baseline" in problems
    assert validate_journal(_write(tmp_path, "k.md", JOURNAL_V6)) == []


def test_a_write_that_raises_a_journal_stamp_rewrites_its_old_names(tmp_path: Path) -> None:
    """A stamping entry (`lens`) raises an archived journal's stamp in the same write; at 6 it
    certifies the body, so the old names go with it."""
    from fr.journal.model import JournalEntry, append_journal_entry

    path = _write(tmp_path, "j.md", JOURNAL_V5)
    entry = JournalEntry(
        kind="lens",
        scope="spec",
        id="lens-security-1",
        created="2026-12-16T00:00:00+00:00",
        title="t",
        lens="security",
    )
    append_journal_entry(path, "x", entry)
    text = path.read_text()
    assert text.startswith(JOURNAL_CURRENT)
    assert "gate=devops" not in text


# --- review p2-r1..p2-r3 -------------------------------------------------------------------

LONG_ENV = "e" + "x" * 30  # 31 characters: what fr wrote before R29a, read, never written


def test_a_merged_spec_with_a_long_environment_still_reads_in_memory() -> None:
    """p2-r1: the refusal is the on-disk migration's; a merged root read across features is
    migrated in memory and must stay readable."""
    text = SPEC_V3.replace("environments: staging, prod", f"environments: staging, {LONG_ENV}")
    out = migrate_text("spec", text, suffix=".md")
    assert "fr_schema: 4" in out and "gate: ops-post\n" in out and LONG_ENV in out


def test_an_indented_environments_line_is_checked_as_the_reader_reads_it(repo: Path) -> None:
    """p2-r2 (c): `_envs` strips the line, so the refusal does too."""
    text = SPEC_V3.replace("environments: staging, prod", f"  environments: staging, {LONG_ENV}")
    path = _spec(repo, text)
    report = run_migrations(repo, dry_run=False)
    assert path.read_text() == text
    assert any(LONG_ENV in f.error for f in report.failed if f.path == path), report.failed


def test_a_level_one_heading_does_not_end_the_verification_section() -> None:
    """p2-r2 (a): `spec_section` ends the section only at a `##` heading."""
    from fr.artifacts.gate_names import old_spec_gates, rewrite_spec

    text = "# S\n\n## Verification\n\nstrategy: candidate\n\n# note\ngate: devops\n"
    assert rewrite_spec(text) == text.replace("gate: devops", "gate: ops-post")
    assert old_spec_gates(text)


@pytest.mark.parametrize("item", ["1. [devops]Apply it.", "1. [devops]"])
def test_a_tag_the_readers_take_as_prose_is_left_as_prose(item: str, tmp_path: Path) -> None:
    """p2-r2 (b): `fr.spec._TAG_RE` needs whitespace and text after the tag; without them
    the item is prose, so the hop leaves it and the validator at 4 accepts it."""
    from fr.artifacts.gate_names import rewrite_spec
    from fr.artifacts.structure import validate_spec

    text = f"---\nfr_schema: 4\n---\n# S\n\n## Test Plan\n\n{item}\n"
    assert rewrite_spec(text) == text
    assert not any("ops-post" in p for p in validate_spec(_write(tmp_path, "s.md", text)))


def test_a_decision_with_an_owner_gate_raises_the_journal_stamp(tmp_path: Path) -> None:
    """p2-r3: a released fr reads `gate=ops-post` as no owner gate, so the write that adds
    one stamps the journal past what that fr reads."""
    from fr.journal.model import JournalEntry, append_journal_entry

    path = _write(tmp_path, "j.md", "<!-- fr:journal-schema=5 -->\n# Journal: x\n")
    entry = JournalEntry(
        kind="decision",
        scope="spec",
        id="d2",
        created="2026-12-16T00:00:00+00:00",
        title="t",
        gate="ops-post",
    )
    append_journal_entry(path, "x", entry)
    assert path.read_text().startswith("<!-- fr:journal-schema=8 -->\n")
