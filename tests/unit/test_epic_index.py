"""Bounded ownership, machine validation and online drift (R13)."""

from __future__ import annotations

import base64
import json

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.epic.index import IndexBlockError, check_index, find_index, patch_index, render_index
from fr.epic.model import parse_epic

from tests.unit.epic_helpers import EPIC

REPO = "derio-net/super-fr"
LINK = f"https://github.com/{REPO}/blob/main/{ARTIFACT_ROOT}/epics/demo.md"
SOURCE = (
    EPIC.replace("The brief.", "The café.\nStill here.\n\nNot in the index.")
    .replace("| first | |", "| first | #1191 |")
    .replace("\n## Non-goals", "| Q1 | A question? | S2 |\n\n## Non-goals")
)


def render(text: str = SOURCE) -> str:
    return render_index(parse_epic(text), "demo", LINK, repo=REPO)


def test_readable_and_machine_index_share_canonical_issues() -> None:
    block = render()
    assert block == render(SOURCE.replace("#1191", "Derio-Net/super-fr#1191"))
    assert block.startswith("<!-- fr-epic:demo -->\nThe café.\nStill here.")
    assert "Not in the index" not in block
    assert f"[Demo epic]({LINK})" in block
    assert "D1: One." in block and "D2: Two." in block
    assert "S1 · first · #1191" in block and "S2 · second · — · needs: S1" in block
    assert "Q1: A question? (blocks: S2)" in block and "**Non-goals**\n\nNone." in block
    parsed = find_index("prefix\n" + block + "\nsuffix")
    assert parsed and parsed.body == block and parsed.data.slug == "demo"
    first, second = parsed.data.sub_features
    assert (first.id, first.issue, first.needs) == ("S1", "#1191", ())
    assert (second.id, second.issue, second.needs) == ("S2", None, ("S1",))


@pytest.mark.parametrize("field", ["Demo epic", "One.", "The café.", "A question?", "None."])
def test_reject_marker_in_authored_fields(field: str) -> None:
    with pytest.raises(IndexBlockError, match="marker"):
        render(SOURCE.replace(field, "<!-- fr-epic-data: bogus -->"))


def test_diff_sanitizes_both_sides_without_normalizing_away_drift() -> None:
    before = render().replace("One.", "One. token=private-first")
    after = before.replace(
        "One. token=private-first", "Two.\x1b[31m\u202e token:\n  private-second"
    )
    diff = check_index(after, "demo", before)
    assert diff and "One." in diff and "Two." in diff
    assert "private-" not in diff and "\x1b" not in diff and "\u202e" not in diff
    assert check_index(after, "demo", after) is None
    assert check_index(after, "demo", after.replace("\u202e", "?"))


def test_reject_foreign_ref() -> None:
    with pytest.raises(ValueError, match="outside"):
        render(SOURCE.replace("#1191", "other/repo#1191"))


@pytest.mark.parametrize(
    "bad",
    [
        "<!-- fr-epic:demo -->",
        "<!-- /fr-epic -->",
        "<!-- fr-epic-data: AA== -->",
        "<!-- fr-epic:demo -->\n<!-- /fr-epic -->",
        "  <!-- fr-epic:demo -->",
        "<!-- fr-epic:demo -->\n<!-- fr-epic:other -->\n<!-- /fr-epic -->",
    ],
)
def test_malformed_is_not_initializable(bad: str) -> None:
    with pytest.raises(IndexBlockError):
        patch_index(bad, "demo", render(), authoritative=None, observed=None)


def test_reject_foreign_truncated_or_ambiguous_blocks() -> None:
    block = render()
    data = block.splitlines()[-2]
    for bad in [
        block + "\n" + block,
        block.replace(data, data + "\n" + data),
        block.split("<!-- /fr-epic -->")[0],
        block.replace(":demo -->", ":other -->"),
        block.replace(data, data.replace(": ", ": !")),
        block.replace(data, ""),
    ]:
        with pytest.raises(IndexBlockError):
            find_index(bad, "demo")


def _encoded(raw: str) -> str:
    data = base64.b64encode(raw.encode()).decode()
    return f"<!-- fr-epic:demo -->\n<!-- fr-epic-data: {data} -->\n<!-- /fr-epic -->"


@pytest.mark.parametrize(
    "raw",
    [
        "{}",
        '{"slug":"demo"}',
        '{"slug":"other","sub_features":[]}',
        '{"slug":"other","slug":"demo","sub_features":[]}',
        '{"slug":"demo","sub_features":[],"unknown":true}',
    ],
)
def test_closed_schema(raw: str) -> None:
    with pytest.raises(IndexBlockError):
        find_index(_encoded(raw))


@pytest.mark.parametrize(
    "change",
    [
        {"id": "S0"},
        {"id": "S2"},
        {"needs": ["S3"]},
        {"needs": ["S2"]},
        {"needs": [1]},
        {"issue": "#0"},
        {"issue": "#02"},
        {"issue": "#2"},
        {"issue": "org/repo#1"},
        {"issue": 1},
        {"surprise": None},
    ],
)
def test_invalid_members_cannot_establish_admission_evidence(change: dict[str, object]) -> None:
    rows = [
        {"id": "S1", "issue": None, "needs": [], **change},
        {"id": "S2", "issue": "#2", "needs": ["S1"]},
    ]
    with pytest.raises(IndexBlockError):
        find_index(_encoded(json.dumps({"slug": "demo", "sub_features": rows})))


def test_absence_only_initializes_and_race_refuses() -> None:
    current = render()
    assert find_index("authored") is None
    assert check_index("authored", "demo", current) == "missing index for demo"
    assert (
        patch_index("authored", "demo", current, authoritative=None, observed=None)
        == "authored\n\n" + current
    )
    for body, observed in [("authored", current), (current, None), (render(EPIC), current)]:
        with pytest.raises(IndexBlockError, match="changed"):
            patch_index(body, "demo", current, authoritative=None, observed=observed)


@pytest.mark.parametrize("suffix", ["", "\r\n\r\nAfter.\r\n", "\nAfter."])
def test_replace_only_authoritative_span_and_preserve_fresh_text(suffix: str) -> None:
    old, new = render(EPIC), render()
    live = old.replace("\n", "\r\n")
    prefix = "New outside comment.\r\n"
    text = prefix + live + suffix
    assert check_index(text, "demo", new, old) is None
    assert patch_index(text, "demo", old, authoritative=None, observed=live) == text
    assert patch_index(text, "demo", new, authoritative=old, observed=live) == prefix + new + suffix
    assert check_index(new, "demo", new, old) is None


@pytest.mark.parametrize("change", ["x" * 5000, "x\n" * 200], ids=["long-line", "many-lines"])
def test_third_version_is_bounded_and_never_overwritten(change: str) -> None:
    current, authoritative = render(), render(EPIC)
    third = current.replace("One.", change)
    diff = check_index(third, "demo", current, authoritative)
    assert diff and "reconcile" in diff and "truncated" in diff
    assert len(diff) < 2200 and len(diff.splitlines()) < 50
    with pytest.raises(IndexBlockError, match="reconcile"):
        patch_index(third, "demo", current, authoritative=authoritative, observed=third)
