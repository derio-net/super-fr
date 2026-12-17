"""The bounded index block: render, extract, decode and patch
(spec 2026-11-29-epics-architect R13, plan 2026-12-epic-forge-2082 P1.T1)."""

from __future__ import annotations

import base64
import json

import pytest
from fr.epic.index import (
    IndexBlockError,
    check_index,
    extract_block,
    parse_block,
    patch_index,
    render_index,
)
from fr.epic.model import parse_epic

from tests.unit.epic_helpers import EPIC

EPIC_WITH_ISSUES = """\
---
fr_schema: 1
issue: derio-net/super-fr#1189
---
# Demo epic

## Brief
The brief with UTF-8: café.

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
| S1 | first | #1191 | | The first. |
| S2 | second | #1192 | S1 | The second. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|
| Q1 | A question? | S1 |

## Non-goals
None.
"""


# ---------------------------------------------------------------------------
# P1.T1.S1  RED: render assertions
# ---------------------------------------------------------------------------


def test_render_contains_brief_first_paragraph() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert "The brief." in block


def test_render_contains_file_link() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert "docs/fr/epics/demo.md" in block


def test_render_contains_decision_ids_and_text() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert "D1" in block and "One." in block
    assert "D2" in block and "Two." in block


def test_render_contains_sub_feature_ids_and_needs() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert "S1" in block and "first" in block
    assert "S2" in block and "second" in block
    # S2 needs S1
    lines = block.splitlines()
    s2_line = next(ln for ln in lines if "S2" in ln and "second" in ln)
    assert "S1" in s2_line


def test_render_contains_non_goals() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert "None." in block


def test_render_has_bounded_markers() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert block.startswith("<!-- fr-epic:demo -->")
    assert "<!-- /fr-epic -->" in block


def test_render_includes_machine_data_line() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert "<!-- fr-epic-data:" in block


def test_decoded_data_matches_epic() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    parsed = parse_block(block, "demo")
    assert parsed.data.slug == "demo"
    sfs = parsed.data.sub_features
    assert len(sfs) == 2
    assert sfs[0].id == "S1" and sfs[0].issue is None and sfs[0].needs == ()
    assert sfs[1].id == "S2" and sfs[1].issue is None and sfs[1].needs == ("S1",)


def test_decoded_data_includes_issue_references() -> None:
    epic = parse_epic(EPIC_WITH_ISSUES)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    parsed = parse_block(block, "demo")
    assert parsed.data.sub_features[0].issue == "#1191"
    assert parsed.data.sub_features[1].issue == "#1192"


def test_render_includes_open_questions() -> None:
    epic = parse_epic(EPIC_WITH_ISSUES)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert "Q1" in block and "A question?" in block


def test_render_no_open_questions_says_none() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    # Open questions section exists but is empty; should say none
    assert "none" in block.lower()


def test_render_is_deterministic() -> None:
    epic = parse_epic(EPIC)
    a = render_index(epic, "demo", "docs/fr/epics/demo.md")
    b = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert a == b


def test_render_handles_utf8_in_brief() -> None:
    epic = parse_epic(EPIC_WITH_ISSUES)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    assert "café" in block


def test_render_rejects_marker_injection_in_decision_text() -> None:
    evil = EPIC.replace("| D1 | One. | d1 |", "| D1 | <!-- fr-epic:demo --> | d1 |")
    epic = parse_epic(evil)
    with pytest.raises(ValueError, match="marker"):
        render_index(epic, "demo", "docs/fr/epics/demo.md")


def test_render_rejects_marker_injection_in_non_goals() -> None:
    evil = EPIC.replace("None.", "<!-- /fr-epic -->")
    epic = parse_epic(evil)
    with pytest.raises(ValueError, match="marker"):
        render_index(epic, "demo", "docs/fr/epics/demo.md")


# ---------------------------------------------------------------------------
# P1.T1.S2  GREEN (also tested here): extract and parse
# ---------------------------------------------------------------------------


def test_extract_block_finds_the_block() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    text = "Before.\n\n" + block + "\n\nAfter."
    extracted = extract_block(text, "demo")
    # Normalize line endings for comparison
    def norm(s: str) -> str:
        return "\n".join(line.rstrip("\r") for line in s.splitlines())
    assert norm(extracted) == norm(block)


def test_extract_block_returns_none_when_absent() -> None:
    assert extract_block("No block here.", "demo") is None


def test_extract_block_raises_on_malformed_open_without_close() -> None:
    text = "<!-- fr-epic:demo -->\nSome content.\n"
    with pytest.raises(IndexBlockError, match="malformed"):
        extract_block(text, "demo")


def test_absent_block_is_distinct_from_malformed() -> None:
    # Absent: no markers at all
    assert extract_block("Just text.", "demo") is None
    # Malformed: open marker without close
    with pytest.raises(IndexBlockError):
        extract_block("<!-- fr-epic:demo -->\npartial\n", "demo")


def test_parse_block_raises_on_wrong_slug() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    with pytest.raises(IndexBlockError, match="slug"):
        parse_block(block, "other")


def test_parse_block_raises_on_missing_data_line() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    no_data = "\n".join(ln for ln in block.splitlines() if "fr-epic-data" not in ln)
    with pytest.raises(IndexBlockError, match="data"):
        parse_block(no_data, "demo")


def test_parse_block_raises_on_duplicate_sub_feature_ids() -> None:
    # Build a data line with duplicate IDs directly
    payload = {
        "slug": "demo",
        "sub_features": [
            {"id": "S1", "issue": None, "needs": []},
            {"id": "S1", "issue": None, "needs": []},  # duplicate
        ],
    }
    encoded = base64.b64encode(
        json.dumps(payload, separators=(",", ":")).encode()
    ).decode()
    block = (
        "<!-- fr-epic:demo -->\nsome text\n"
        "<!-- fr-epic-data: " + encoded + " -->\n<!-- /fr-epic -->"
    )
    with pytest.raises(IndexBlockError, match="duplicate"):
        parse_block(block, "demo")


# ---------------------------------------------------------------------------
# P1.T1.S3  REFACTOR: boundary parser sharing, patch, check
# ---------------------------------------------------------------------------


def test_patch_index_inserts_into_text_without_block() -> None:
    epic = parse_epic(EPIC)
    text = "# File\n\nSome content.\n"
    patched = patch_index(text, epic, "demo", "docs/fr/epics/demo.md")
    assert "<!-- fr-epic:demo -->" in patched
    assert "<!-- /fr-epic -->" in patched
    # original content preserved exactly
    assert patched.startswith("# File\n\nSome content.\n")


def test_patch_index_replaces_existing_block() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    text = "# File\n\n" + block + "\n\nAfter.\n"
    # Update sub-feature with an issue
    epic2_text = EPIC.replace(
        "| S1 | first | | | The first. |",
        "| S1 | first | #1191 | | The first. |",
    )
    epic2 = parse_epic(epic2_text)
    patched = patch_index(text, epic2, "demo", "docs/fr/epics/demo.md")
    parsed = parse_block(extract_block(patched, "demo"), "demo")
    assert parsed.data.sub_features[0].issue == "#1191"
    # bytes outside the block are preserved exactly
    assert patched.startswith("# File\n\n")
    assert patched.endswith("\n\nAfter.\n")


def test_patch_index_is_idempotent() -> None:
    epic = parse_epic(EPIC)
    text = "# Original text.\n"
    p1 = patch_index(text, epic, "demo", "docs/fr/epics/demo.md")
    p2 = patch_index(p1, epic, "demo", "docs/fr/epics/demo.md")
    assert p1 == p2


def test_patch_index_raises_when_observed_block_disappears() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    text_without = "Before.\n\nSomething else replaced it.\n"
    with pytest.raises(IndexBlockError, match="disappear"):
        patch_index(text_without, epic, "demo", "docs/fr/epics/demo.md", observed=block)


def test_patch_index_preserves_crlf_outside_block() -> None:
    """CRLF bytes outside the block are preserved verbatim."""
    epic = parse_epic(EPIC)
    text = "Line one.\r\nLine two.\r\n"
    patched = patch_index(text, epic, "demo", "docs/fr/epics/demo.md")
    assert patched.startswith("Line one.\r\nLine two.\r\n")


def test_check_index_returns_none_when_matches() -> None:
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    text = "Before.\n\n" + block + "\n"
    assert check_index(text, "demo", block) is None


def test_check_index_returns_diff_when_third_version() -> None:
    epic = parse_epic(EPIC)
    epic2_text = EPIC.replace(
        "| S1 | first | | | The first. |",
        "| S1 | first | #1191 | | The first. |",
    )
    block_v1 = render_index(epic, "demo", "docs/fr/epics/demo.md")
    block_v2 = render_index(parse_epic(epic2_text), "demo", "docs/fr/epics/demo.md")
    text = "Before.\n\n" + block_v1 + "\n"
    # Neither v1 nor v2 match the current (we pass v2 as expected): diff returned
    # Actually for the third-version test: the text has v1, we check against v2
    diff = check_index(text, "demo", block_v2)
    assert diff is not None and len(diff) > 0


def test_check_index_accepts_alternate_authoritative_render() -> None:
    """check_index accepts any of the provided renders as valid."""
    epic = parse_epic(EPIC)
    block = render_index(epic, "demo", "docs/fr/epics/demo.md")
    text = "Before.\n\n" + block + "\n"
    # Pass two renders: a wrong one and the correct one
    wrong = "<!-- fr-epic:demo -->\nWrong content.\n<!-- /fr-epic -->"
    assert check_index(text, "demo", wrong, block) is None


def test_check_index_returns_none_for_absent_block() -> None:
    assert check_index("No block here.", "demo", "anything") is None
