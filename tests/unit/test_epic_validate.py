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
