"""The epic file's model: parse the front matter, sections and three tables
(spec 2026-11-29-epics-architect R2, Design A)."""

from __future__ import annotations

import pytest
from fr.epic.model import (
    SECTIONS,
    Decision,
    Epic,
    EpicError,
    OpenQuestion,
    SubFeature,
    brief_first_paragraph,
    parse_epic,
)

EXAMPLE = """\
---
fr_schema: 1
issue: derio-net/super-fr#1652
---
# Event-driven, à la carte super-fr

## Brief
super-fr becomes event-driven,
and à la carte.

A second paragraph.

## Vocabulary
A station is a place work happens.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D2 | Two staffings: `solo` and `stations`. | d2 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | config-homes | #1653 | | Configuration homes: D12 to D15. |
| S2 | alacarte-settings | #1654 | S1 | À la carte settings. |
| S3 | third | | S1 ,  S2 | Third. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|
| Q1 | Where do stations live? | S2, S3 |

## Non-goals
Cross-repo epics.
"""


def test_the_example_epic_parses() -> None:
    epic = parse_epic(EXAMPLE)
    assert isinstance(epic, Epic)
    assert epic.schema == 1
    assert epic.issue == "derio-net/super-fr#1652"
    assert epic.title == "Event-driven, à la carte super-fr"
    assert epic.decisions == (Decision("D2", "Two staffings: `solo` and `stations`.", "d2"),)
    assert epic.sub_features == (
        SubFeature("S1", "config-homes", "#1653", (), "Configuration homes: D12 to D15."),
        SubFeature("S2", "alacarte-settings", "#1654", ("S1",), "À la carte settings."),
        SubFeature("S3", "third", None, ("S1", "S2"), "Third."),
    )
    assert epic.open_questions == (OpenQuestion("Q1", "Where do stations live?", ("S2", "S3")),)
    assert epic.section_order == SECTIONS
    assert epic.sections["Non-goals"].strip() == "Cross-repo epics."


def test_rows_keep_their_line_numbers() -> None:
    epic = parse_epic(EXAMPLE)
    lines = EXAMPLE.splitlines()
    assert lines[epic.decisions[0].line - 1].startswith("| D2 ")
    assert lines[epic.sub_features[2].line - 1].startswith("| S3 ")
    assert lines[epic.open_questions[0].line - 1].startswith("| Q1 ")


def test_an_empty_table_parses_to_an_empty_tuple() -> None:
    text = EXAMPLE.replace("| Q1 | Where do stations live? | S2, S3 |\n", "")
    assert parse_epic(text).open_questions == ()


def test_a_file_without_front_matter_is_refused() -> None:
    with pytest.raises(EpicError, match="line 1"):
        parse_epic(EXAMPLE.split("---\n", 2)[2])


def test_a_non_mapping_front_matter_is_refused() -> None:
    with pytest.raises(EpicError, match="line 1.*mapping"):
        parse_epic("---\n- a\n- b\n---\n# T\n")


def test_a_table_with_other_headers_is_refused_naming_the_line() -> None:
    text = EXAMPLE.replace("| ID | Question | Blocks |", "| ID | Question | Blocked |")
    line = text.splitlines().index("| ID | Question | Blocked |") + 1
    with pytest.raises(EpicError, match=f"line {line}:.*Blocks"):
        parse_epic(text)


def test_a_row_with_the_wrong_cell_count_is_refused_naming_the_line() -> None:
    text = EXAMPLE.replace("| D2 | Two staffings: `solo` and `stations`. | d2 |", "| D2 | x |")
    line = text.splitlines().index("| D2 | x |") + 1
    with pytest.raises(EpicError, match=f"line {line}:"):
        parse_epic(text)


def test_a_heading_inside_a_fenced_block_is_not_a_section() -> None:
    text = EXAMPLE.replace(
        "A station is a place work happens.\n",
        "A station is a place work happens.\n```\n## Decisions\n```\n",
    )
    epic = parse_epic(text)
    assert epic.section_order == SECTIONS
    assert "## Decisions" in epic.sections["Vocabulary"]


def test_brief_first_paragraph_is_the_first_paragraph_under_brief() -> None:
    assert brief_first_paragraph(parse_epic(EXAMPLE)) == (
        "super-fr becomes event-driven,\nand à la carte."
    )


def test_needs_cycle_finds_a_cycle_and_none_without_one() -> None:
    from fr.epic.model import needs_cycle

    def sub(ident: str, *needs: str) -> SubFeature:
        return SubFeature(ident, ident.lower(), None, needs, "")

    assert needs_cycle([sub("S1"), sub("S2", "S1"), sub("S3", "S1", "S2")]) is None
    assert needs_cycle([sub("S1", "S2"), sub("S2", "S1")]) == ("S1", "S2", "S1")
    assert needs_cycle([sub("S1", "S1")]) == ("S1", "S1")
    assert needs_cycle([sub("S1", "S9"), sub("S2", "S3"), sub("S3", "S4"), sub("S4", "S2")]) == (
        "S2",
        "S3",
        "S4",
        "S2",
    )


def test_a_chart_without_the_relationships_table_has_none() -> None:
    epic = parse_epic(EXAMPLE)
    assert epic.relationships == ()
    assert "Relationships" not in SECTIONS, "the table is optional"


def test_the_relationships_table_parses_to_rows_with_their_lines() -> None:
    from fr.epic.model import Relationship

    from tests.unit.epic_helpers import EPIC, charted

    text = charted(EPIC)
    epic = parse_epic(text)
    assert epic.relationships == (
        Relationship("L1", "part-of", None, "epic:ops", "The overview explains the split.", None),
        Relationship(
            "L2", "needs", "S2", "epic:observe#S2", "Reads its observation contract.", "D1"
        ),
        Relationship("L3", "related", None, "#1730", "Existing owner.", None),
    )
    lines = text.splitlines()
    assert lines[epic.relationships[1].line - 1].startswith("| L2 ")
    assert epic.section_order[-2:] == ("Relationships", "Non-goals")


def test_a_second_relationships_section_is_refused_naming_its_line() -> None:
    from tests.unit.epic_helpers import EPIC, charted

    text = charted(EPIC)
    again = (
        "## Relationships\n| ID | Kind | From | To | Why | Decision |\n"
        "|----|------|------|----|-----|----------|\n\n"
    )
    text = text.replace("## Non-goals", again + "## Non-goals")
    line = (
        text.splitlines().index("## Relationships", text.splitlines().index("## Relationships") + 1)
        + 1
    )
    with pytest.raises(EpicError, match=f"line {line}: a second `## Relationships` section"):
        parse_epic(text)


@pytest.mark.parametrize("heading", ["Relationship", "Non-goals"])
def test_a_relationships_table_under_another_heading_is_refused(heading: str) -> None:
    from tests.unit.epic_helpers import EPIC, charted

    text = charted(EPIC).replace("## Relationships", f"## {heading}", 1)
    line = text.splitlines().index("| ID | Kind | From | To | Why | Decision |") + 1
    with pytest.raises(EpicError, match=f"line {line}: a Relationships table under `## {heading}`"):
        parse_epic(text)


def test_a_relationships_table_in_a_fence_is_prose() -> None:
    fenced = (
        "A station is a place work happens.\n```\n| ID | Kind | From | To | Why | Decision |\n```\n"
    )
    epic = parse_epic(EXAMPLE.replace("A station is a place work happens.\n", fenced))
    assert epic.relationships == ()


RELATIONSHIPS_TABLE = (
    "## Relationships\n| ID | Kind | From | To | Why | Decision |\n"
    "|----|------|------|----|-----|----------|\n"
    "| L1 | needs | S2 | epic:observe#S2 | Reads its contract. | D1 |\n\n"
)


@pytest.mark.parametrize(
    "fence",
    [
        "```\n~~~\n```\n",
        "~~~\n```\n~~~\n",
        "```\n```text\n```\n",
        "````\n```\n````\n",
        "```\n````\n",
    ],
    ids=["tildes-in-backticks", "backticks-in-tildes", "info-string", "longer", "longer-close"],
)
def test_a_fence_closes_only_with_its_own_marker(fence: str) -> None:
    text = EXAMPLE.replace("fr_schema: 1", "fr_schema: 2").replace(
        "A station is a place work happens.\n", "A station is a place work happens.\n" + fence
    )
    epic = parse_epic(text.replace("## Non-goals", RELATIONSHIPS_TABLE + "## Non-goals"))
    assert [r.id for r in epic.relationships] == ["L1"]
    assert epic.section_order[-2:] == ("Relationships", "Non-goals")


@pytest.mark.parametrize("fence", ["```\n", "~~~~\n~~~\n", "```\n~~~\n"])
def test_a_fence_open_at_the_end_of_the_file_is_refused(fence: str) -> None:
    text = EXAMPLE.replace(
        "A station is a place work happens.\n", "A station is a place work happens.\n" + fence
    )
    line = text.splitlines().index(fence.splitlines()[0]) + 1
    with pytest.raises(EpicError, match=f"line {line}: a code fence that is never closed"):
        parse_epic(text)


@pytest.mark.parametrize("later", ["", "\n```text\nAn aside.\n```\n"], ids=["alone", "then-fence"])
@pytest.mark.parametrize(
    "before",
    [
        "```fr epic links``` shows them.\n\n",
        "```\n" + "\n".join(RELATIONSHIPS_TABLE.splitlines()[1:3]) + "\n| L9 | example |\n```\n\n",
    ],
    ids=["code-span", "fenced-example"],
)
def test_prose_before_the_relationships_table_never_hides_its_rows(before: str, later: str) -> None:
    heading, table = RELATIONSHIPS_TABLE.split("\n", 1)
    section = f"{heading}\n{before}{table}{later}\n"
    text = EXAMPLE.replace("fr_schema: 1", "fr_schema: 2")
    [row] = parse_epic(text.replace("## Non-goals", section + "## Non-goals")).relationships
    assert (row.id, row.source, row.target) == ("L1", "S2", "epic:observe#S2")


def test_a_table_line_in_a_fence_of_a_section_body_is_prose() -> None:
    text = EXAMPLE.replace(
        "## Open questions\n", "```\n~~~\n| S9 | x | | | y |\n```\n\n## Open questions\n", 1
    )
    assert [s.id for s in parse_epic(text).sub_features] == ["S1", "S2", "S3"]
