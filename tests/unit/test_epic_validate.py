"""The epic kind's structure validator: each refusal of spec 2026-11-29-epics-architect R3."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts.structure import validate_epic

VALID = """\
---
fr_schema: 1
issue: derio-net/super-fr#1652
---
# An epic

## Brief
The brief.

## Vocabulary
Words.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | One. | d1 |
| D2 | Two. | d2 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | first | #1653 | | The first. |
| S2 | second | derio-net/super-fr#1654 | S1 | The second. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|
| Q1 | Why? | S2 |

## Non-goals
None.
"""


def _problems(tmp_path: Path, text: str) -> list[str]:
    path = tmp_path / "epic.md"
    path.write_text(text)
    return validate_epic(path)


def _line(text: str, needle: str) -> int:
    return next(i for i, ln in enumerate(text.splitlines(), start=1) if needle in ln)


def test_a_valid_epic_has_no_problems(tmp_path: Path) -> None:
    assert _problems(tmp_path, VALID) == []


def test_an_unparseable_file_is_its_parse_error(tmp_path: Path) -> None:
    problems = _problems(tmp_path, VALID.split("---\n", 2)[2])
    assert len(problems) == 1 and problems[0].startswith("line 1:")


def test_a_missing_section_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("## Vocabulary\nWords.\n\n", "")
    assert any("## Vocabulary" in p and "missing" in p for p in _problems(tmp_path, text))


def test_sections_out_of_order_are_refused(tmp_path: Path) -> None:
    text = VALID.replace(
        "## Brief\nThe brief.\n\n## Vocabulary\nWords.\n",
        "## Vocabulary\nWords.\n\n## Brief\nThe brief.\n",
    )
    problems = _problems(tmp_path, text)
    assert any("order" in p and p.startswith("line ") for p in problems), problems


def test_a_missing_title_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("# An epic\n", "")
    assert any("`# ` title" in p for p in _problems(tmp_path, text))


def test_a_duplicate_decision_id_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("| D2 | Two. | d2 |", "| D1 | Two. | d2 |")
    line = _line(text, "| D1 | Two.")
    assert any(p.startswith(f"line {line}:") and "D1" in p for p in _problems(tmp_path, text))


def test_malformed_ids_are_refused(tmp_path: Path) -> None:
    text = (
        VALID.replace("| D2 | Two.", "| D0x | Two.")
        .replace("| S2 | second", "| S | second")
        .replace("| Q1 | Why?", "| q1 | Why?")
    )
    problems = _problems(tmp_path, text)
    for bad in ("D0x", "`S`", "q1"):
        assert any(bad in p and "malformed" in p for p in problems), (bad, problems)


def test_a_needs_entry_naming_no_sub_feature_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("| S1 | The second.", "| S9 | The second.")
    line = _line(text, "| S9 |")
    assert any(
        p.startswith(f"line {line}:") and "S9" in p and "Needs" in p
        for p in _problems(tmp_path, text)
    )


def test_a_blocks_entry_naming_no_sub_feature_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("| Q1 | Why? | S2 |", "| Q1 | Why? | S7 |")
    assert any("S7" in p and "Blocks" in p for p in _problems(tmp_path, text))


def test_a_needs_cycle_is_reported_once_naming_the_cycle(tmp_path: Path) -> None:
    text = VALID.replace("| S1 | first | #1653 | |", "| S1 | first | #1653 | S2 |")
    cycles = [p for p in _problems(tmp_path, text) if "cycle" in p]
    assert len(cycles) == 1
    assert "S1" in cycles[0] and "S2" in cycles[0]


def test_a_sub_feature_slug_used_twice_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("| S2 | second |", "| S2 | first |")
    assert any("first" in p and "slug" in p for p in _problems(tmp_path, text))


def test_an_issue_cell_in_another_repo_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("derio-net/super-fr#1654", "derio-net/other#1654")
    assert any("derio-net/other#1654" in p for p in _problems(tmp_path, text))


def test_a_malformed_issue_cell_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("| #1653 |", "| issue 1653 |")
    assert any("issue 1653" in p for p in _problems(tmp_path, text))


def test_without_issue_the_qualified_cells_must_agree(tmp_path: Path) -> None:
    base = VALID.replace("issue: derio-net/super-fr#1652\n", "")
    assert _problems(tmp_path, base) == [], "a bare #n beside one qualified ref is fine"
    text = base.replace("| #1653 |", "| derio-net/other#1653 |")
    problems = _problems(tmp_path, text)
    assert any("derio-net/other#1653" in p or "derio-net/super-fr#1654" in p for p in problems)


def test_an_epic_issue_that_is_not_a_ref_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("issue: derio-net/super-fr#1652", "issue: '#1652'")
    assert any("issue:" in p and "#1652" in p for p in _problems(tmp_path, text))


def _problems(tmp_path: Path, text: str) -> list[str]:
    path = tmp_path / "e.md"
    path.write_text(text)
    return validate_epic(path)


def test_a_repeated_section_is_reported_at_the_repeat(tmp_path: Path) -> None:
    text = VALID + "\n## Brief\nAgain.\n"
    line = text.splitlines().index("## Brief", 10) + 1
    assert _problems(tmp_path, text) == [f"line {line}: section `## Brief` appears twice"]


@pytest.mark.parametrize(
    ("old", "new", "what"),
    [
        ("| S2 | second |", "| S1 | second |", "duplicate sub-feature id S1"),
        (
            "| Q1 | Why? | S2 |",
            "| Q1 | Why? | S2 |\n| Q1 | How? | S1 |",
            "duplicate open question id Q1",
        ),
    ],
)
def test_a_duplicate_sub_feature_or_question_id_is_refused(
    tmp_path: Path, old: str, new: str, what: str
) -> None:
    assert any(what in p for p in _problems(tmp_path, VALID.replace(old, new)))


def test_a_row_after_a_break_is_refused_not_dropped(tmp_path: Path) -> None:
    """A row a reader sees and the parser does not (review p1-r2)."""
    text = VALID.replace("| D2 | Two. | d2 |", "| D2 | Two. | d2 |\n\n| D1 | dup | d3 |")
    (problem,) = _problems(tmp_path, text)
    assert "a table line after the Decisions table ended" in problem


def test_a_delimiter_of_the_wrong_width_is_refused(tmp_path: Path) -> None:
    text = VALID.replace("|----|----------|---------|", "|----|")
    (problem,) = _problems(tmp_path, text)
    assert "the Decisions table needs a delimiter line of 3 cells" in problem


@pytest.mark.parametrize("slug", ["../x", "a b", "a/b", "a:b", "a#b", ".hidden"])
def test_a_sub_feature_slug_must_be_a_slug(tmp_path: Path, slug: str) -> None:
    (problem,) = _problems(tmp_path, VALID.replace("| S1 | first |", f"| S1 | {slug} |"))
    assert f"sub-feature S1's slug `{slug}` is not a slug" in problem


def _checkout(tmp_path: Path, origin: str) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "remote", "add", "origin", f"https://github.com/{origin}.git"],
        cwd=tmp_path,
        check=True,
    )
    return tmp_path


def test_an_issue_in_another_repo_than_the_checkout_is_refused(tmp_path: Path) -> None:
    """R3: the epic's own repo is the checkout's origin (review p1-r1)."""
    root = _checkout(tmp_path, "example-org/elsewhere")
    problems = _problems(root, VALID)
    assert any(
        "issue: derio-net/super-fr#1652 is in another repo than this one" in p for p in problems
    )
    assert any("S2's Issue `derio-net/super-fr#1654` is in another repo" in p for p in problems)


def test_an_epic_in_its_own_checkout_is_valid_whatever_the_case(tmp_path: Path) -> None:
    assert _problems(_checkout(tmp_path, "Derio-Net/Super-FR"), VALID) == []


def test_a_qualified_cell_is_checked_against_the_checkout_with_no_issue_key(
    tmp_path: Path,
) -> None:
    root = _checkout(tmp_path, "example-org/elsewhere")
    text = VALID.replace("issue: derio-net/super-fr#1652\n", "")
    (problem,) = _problems(root, text)
    assert "S2's Issue `derio-net/super-fr#1654` is in another repo than this one" in problem


# --- the optional Relationships table (spec 2026-12-batch-epic-relationships R1-R3) --------

from tests.unit.epic_helpers import charted  # noqa: E402

ROWS = """\
| L1 | part-of | | epic:ops | The overview explains the split. | |
| L2 | needs | S2 | epic:observe#S2 | Reads its observation contract. | D1 |
| L3 | related | S1 | #1730 | Existing owner. | |
"""


def _charted(
    tmp_path: Path, rows: str, *, stamp: int = 2, text: str = VALID
) -> tuple[str, list[str]]:
    full = charted(text, rows, stamp=stamp)
    path = tmp_path / "demo.md"
    path.write_text(full)
    return full, validate_epic(path)


def test_a_chart_with_a_valid_table_has_no_problems(tmp_path: Path) -> None:
    assert _charted(tmp_path, ROWS)[1] == []
    assert _problems(tmp_path, VALID.replace("fr_schema: 1", "fr_schema: 2")) == []


@pytest.mark.parametrize(
    ("row", "needle"),
    [
        ("| X1 | related | | #5 | Why. | |", "malformed relationship id `X1`"),
        ("| L3 | related | | #5 | Why. | |", "duplicate relationship id L3"),
        ("| L4 | blocks | | #5 | Why. | |", "L4's Kind `blocks` is not part-of, needs or related"),
        ("| L4 | related | | #5 | | |", "L4 has no Why"),
        ("| L4 | related | S9 | #5 | Why. | |", "L4's From names S9, no sub-feature of this epic"),
        ("| L4 | related | first | #5 | Why. | |", "L4's From `first` is neither empty nor S<n>"),
        ("| L4 | needs | S1 | observe#S2 | Why. | |", "L4's To `observe#S2`"),
        ("| L4 | needs | S1 | #5 | Why. | |", "L4's To `#5`"),
        ("| L4 | related | | epic:a/b | Why. | |", "L4's To `epic:a/b`"),
        ("| L4 | part-of | | epic:ops#S1 | Why. | |", "L4's To `epic:ops#S1`"),
        ("| L4 | part-of | S1 | epic:top | Why. | |", "L4 is part-of: its From must be empty"),
        ("| L4 | part-of | | epic:top | Why. | |", "more than one part-of (L1, L4)"),
        ("| L4 | needs | | epic:observe#S2 | Why. | D1 |", "L4 binds"),
        ("| L4 | needs | S1 | epic:observe | Why. | D1 |", "L4 binds"),
        ("| L4 | related | S1 | #1730 | Again. | |", "L4 repeats L3"),
        ("| L4 | related | | epic:demo | Why. | |", "L4 links its own chart"),
        ("| L4 | needs | S1 | epic:observe#S1 | Why. | D7 |", "L4's Decision names D7"),
        ("| L4 | needs | S1 | epic:observe#S1 | Why. | one |", "L4's Decision `one`"),
    ],
)
def test_each_refusal_of_the_table_names_its_line(tmp_path: Path, row: str, needle: str) -> None:
    full, problems = _charted(tmp_path, ROWS + row + "\n")
    line = _line(full, row)
    assert any(p.startswith(f"line {line}:") and needle in p for p in problems), problems


def test_a_withdrawn_decision_cannot_bind(tmp_path: Path) -> None:
    text = VALID.replace("| D1 | One. | d1 |", "| D1 | withdrawn | d1 |")
    full, problems = _charted(tmp_path, ROWS, text=text)
    line = _line(full, "| L2 |")
    assert any(p.startswith(f"line {line}:") and "D1 is withdrawn" in p for p in problems)


def test_the_table_after_non_goals_is_out_of_order(tmp_path: Path) -> None:
    text = charted(VALID, ROWS)
    head, table, tail = text.partition("## Relationships")
    table, _, non_goals = (table + tail).partition("## Non-goals")
    moved = head + "## Non-goals" + non_goals.rstrip("\n") + "\n\n" + table
    (tmp_path / "demo.md").write_text(moved)
    line = _line(moved, "## Relationships")
    problems = validate_epic(tmp_path / "demo.md")
    assert any(p.startswith(f"line {line}:") and "out of order" in p for p in problems), problems


def test_a_stamp_one_chart_that_holds_the_table_is_refused(tmp_path: Path) -> None:
    full, problems = _charted(tmp_path, ROWS, stamp=1)
    line = _line(full, "## Relationships")
    assert any(p.startswith(f"line {line}:") and "set `fr_schema: 2`" in p for p in problems)


def test_a_related_issue_of_another_repository_is_refused(tmp_path: Path) -> None:
    root = _checkout(tmp_path, "derio-net/super-fr")
    rows = ROWS + "| L4 | related | | example-org/other#5 | Why. | |\n"
    full = charted(VALID, rows)
    (root / "demo.md").write_text(full)
    problems = validate_epic(root / "demo.md")
    line = _line(full, "| L4 |")
    assert any(p.startswith(f"line {line}:") and "another repo" in p for p in problems)
    rows = ROWS + "| L4 | related | | Derio-Net/Super-FR#5 | Why. | |\n"
    (root / "demo.md").write_text(charted(VALID, rows))
    assert validate_epic(root / "demo.md") == []


def test_a_misspelt_relationships_heading_is_refused(tmp_path: Path) -> None:
    full = charted(VALID, ROWS).replace("## Relationships", "## Relationship")
    (problem,) = _charted_text(tmp_path, full)
    assert "a Relationships table under `## Relationship`" in problem


def _charted_text(tmp_path: Path, text: str) -> list[str]:
    path = tmp_path / "demo.md"
    path.write_text(text)
    return validate_epic(path)


LEGAL = """\
| L4 | needs | | epic:observe | A whole chart, suggested. | |
| L5 | needs | S1 | epic:observe | To a whole chart, suggested. | |
| L6 | needs | | epic:observe#S1 | From the whole chart, suggested. | |
| L7 | related | | epic:observe#S2 | A child of another chart. | |
"""


def test_every_legal_form_of_a_row_has_no_problems(tmp_path: Path) -> None:
    assert _charted(tmp_path, ROWS + LEGAL)[1] == []


def test_a_chart_in_an_epic_root_names_its_own_slug_by_its_directory(tmp_path: Path) -> None:
    path = tmp_path / "demo" / "epic.md"
    path.parent.mkdir()
    full = charted(VALID, ROWS + "| L4 | related | | epic:demo | Why. | |\n")
    path.write_text(full)
    line = _line(full, "| L4 |")
    problems = validate_epic(path)
    assert any(p.startswith(f"line {line}:") and "L4 links its own chart" in p for p in problems)
