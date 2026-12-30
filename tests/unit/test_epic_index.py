"""Bounded ownership, machine validation and online drift (R13)."""

from __future__ import annotations

import base64
import json

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.epic.index import (
    IndexBlockError,
    check_index,
    find_index,
    index_data,
    patch_index,
    render_index,
)
from fr.epic.links import Charts, Disclosed, charts_from, disclosure, recorded
from fr.epic.model import Epic, EpicError, parse_epic

from tests.unit.epic_helpers import EPIC, RELATIONSHIP_ROWS, charted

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


# --- relationships in the published index (spec 2026-12-batch-epic-relationships R9, R10) ----

GOLDEN = (
    "<!-- fr-epic:demo -->\nThe café.\nStill here.\n\n"
    f"[Demo epic]({LINK})\n\n**Decisions**\n\n- D1: One.\n- D2: Two.\n\n"
    "**Sub-features**\n\n- S1 · first · #1191: The first.\n"
    "- S2 · second · — · needs: S1: The second.\n\n"
    "**Open questions**\n\n- Q1: A question? (blocks: S2)\n\n**Non-goals**\n\nNone.\n\n"
    "<!-- fr-epic-data: eyJzbHVnIjoiZGVtbyIsInN1Yl9mZWF0dXJlcyI6W3siaWQiOiJTMSIsImlzc3VlIjoiIz"
    "ExOTEiLCJuZWVkcyI6W119LHsiaWQiOiJTMiIsImlzc3VlIjpudWxsLCJuZWVkcyI6WyJTMSJdfV19 -->\n"
    "<!-- /fr-epic -->"
)

ROWS = (
    RELATIONSHIP_ROWS
    + "| L4 | needs | | epic:observe | Shares the queue. | |\n"
    + "| L5 | needs | S1 | epic:hidden#S3 | Waits on the secret plan. | D2 |\n"
    + "| L6 | related | | epic:quiet-plans | A quiet reason. | |\n"
)


def _other(issue: str | None = None, s2: str = "") -> str:
    """Another chart: its parent *issue* (none by default) and the issue of its S2."""
    text = EPIC.replace("| second | |", f"| second | {s2} |")
    return text.replace("fr_schema: 1\n", f"fr_schema: 1\nissue: {issue}\n") if issue else text


def _charts(text: str) -> tuple[Charts, Epic]:
    texts = {
        "demo": ("demo.md", text),
        "ops": ("ops.md", _other(f"{REPO}#40")),
        "observe": ("observe.md", _other(f"{REPO}#41", "#42")),
        "hidden": ("hidden.md", _other()),
        "quiet-plans": ("quiet-plans.md", _other()),
    }
    charts = charts_from(texts, closed=frozenset, specs=list)
    return charts, charts.charts["demo"].epic


def _disclosed(text: str = charted(SOURCE, ROWS)) -> str:
    charts, epic = _charts(text)
    return render_index(epic, "demo", LINK, repo=REPO, disclosure=disclosure(charts, epic, REPO))


def _payload(block: str) -> dict[str, object]:
    data = block.splitlines()[-2].removeprefix("<!-- fr-epic-data: ").removesuffix(" -->")
    decoded: dict[str, object] = json.loads(base64.b64decode(data))
    return decoded


def test_a_chart_without_relationships_keeps_its_bytes() -> None:
    assert render() == GOLDEN
    assert _disclosed(SOURCE) == GOLDEN
    # A table with no rows is no relationship either.
    assert _disclosed(charted(SOURCE, "")) == GOLDEN


def test_a_disclosed_row_names_issues_reason_and_whether_it_binds() -> None:
    block = _disclosed()
    section = block.split("**Relationships**\n\n", 1)[1].split("\n\n**Non-goals**", 1)[0]
    assert block.index("**Open questions**") < block.index("**Relationships**")
    assert section.splitlines() == [
        "- L1 · part-of #40: The overview explains the split.",
        "- L2 · S2 needs S2 of #41 (#42) · prerequisite: Reads its observation contract.",
        "- L3 · related #1730: Existing owner.",
        "- L4 · needs #41 · suggestion: Shares the queue.",
        "- 2 relationships to charts with no issue, 1 of them a prerequisite",
    ]
    assert "S2 needs S1 of #41 (no issue yet)" in _disclosed(
        charted(SOURCE, ROWS).replace("epic:observe#S2", "epic:observe#S1")
    )


def test_a_chart_with_no_parent_issue_is_only_counted() -> None:
    block = _disclosed()
    decoded = json.dumps(_payload(block))
    for secret in ("hidden", "quiet-plans", "Waits on the secret plan", "A quiet reason", "S3"):
        assert secret not in block and secret not in decoded


def test_the_machine_line_carries_each_row_with_its_null_pattern() -> None:
    block = _disclosed()
    links = _payload(block)["links"]

    def row(lid: str, kind: str, source: str | None, binding: bool, *target: str | None) -> dict:
        epic, child, issue = target
        return {"id": lid, "kind": kind, "from": source, "binding": binding,
                "epic": epic, "child": child, "issue": issue}  # fmt: skip

    assert links == [
        row("L1", "part-of", None, False, "#40", None, None),
        row("L2", "needs", "S2", True, "#41", "S2", "#42"),
        row("L3", "related", None, False, None, None, "#1730"),
        row("L4", "needs", None, False, "#41", None, None),
        row("L5", "needs", "S1", True, None, None, None),
        row("L6", "related", None, False, None, None, None),
    ]
    parsed = find_index(block, "demo")
    assert parsed and [link.id for link in parsed.data.links] == [f"L{n}" for n in range(1, 7)]
    assert parsed.data.links[4].binding and not parsed.data.links[4].disclosed


def _links(*links: dict[str, object]) -> dict[str, object]:
    rows = [{"id": "S1", "issue": None, "needs": []}, {"id": "S2", "issue": "#2", "needs": []}]
    return {"slug": "demo", "sub_features": rows, "links": list(links)}


GOOD = {"id": "L1", "kind": "needs", "from": "S1", "binding": True,
        "epic": "#7", "child": "S2", "issue": "#8"}  # fmt: skip


@pytest.mark.parametrize(
    "change",
    [
        {"id": "L0"},
        {"id": "S1"},
        {"id": 1},
        {"kind": "blocks"},
        {"from": "S9"},
        {"from": 1},
        {"binding": 1},
        {"binding": "true"},
        {"epic": "7"},
        {"epic": "#0"},
        {"issue": "org/repo#8"},
        {"issue": "#" + "9" * 5000},
        {"epic": "#" + "9" * 5000},
        {"child": "L1"},
        {"surprise": None},
        # null patterns
        {"epic": None},
        {"epic": None, "child": None},
        {"child": None},
        {"kind": "needs", "epic": None, "child": None, "binding": False},
        {"from": None},
        {"kind": "part-of", "binding": False},
        {"kind": "part-of", "from": "S1", "binding": False, "child": None, "issue": None},
        {"kind": "part-of", "from": None, "binding": True, "child": None, "issue": None},
        {"kind": "related", "binding": True},
        {"binding": True, "child": None, "issue": None},
    ],
)
def test_every_malformed_links_list_is_refused(change: dict[str, object]) -> None:
    with pytest.raises(IndexBlockError):
        find_index(_encoded(json.dumps(_links({**GOOD, **change}))))


@pytest.mark.parametrize(
    "links",
    [
        "{}",
        '"L1"',
        '[["L1"]]',
        json.dumps([GOOD, GOOD]),
    ],
)
def test_a_links_key_that_is_no_list_of_rows_is_refused(links: str) -> None:
    raw = json.dumps(_links()).replace('"links": []', f'"links": {links}')
    with pytest.raises(IndexBlockError):
        find_index(_encoded(raw))


def test_an_empty_links_list_is_refused_in_a_block_and_kept_in_facts() -> None:
    with pytest.raises(IndexBlockError, match="links"):
        find_index(_encoded(json.dumps(_links())))
    assert index_data(_links(), "demo", facts=True).links == ()
    legal = [
        GOOD,
        {**GOOD, "id": "L2", "issue": None},
        {**GOOD, "id": "L3", "epic": None, "child": None, "issue": None},
        {**GOOD, "id": "L4", "kind": "related", "binding": False, "epic": None, "child": None},
        {**GOOD, "id": "L5", "kind": "part-of", "binding": False, "from": None, "child": None,
         "issue": None},
        {**GOOD, "id": "L6", "binding": False, "from": None, "child": None, "issue": None},
    ]  # fmt: skip
    parsed = find_index(_encoded(json.dumps(_links(*legal))))
    assert parsed and len(parsed.data.links) == 6


def test_drift_names_a_related_chart_only_when_the_index_has_links() -> None:
    plain, linked = render(), _disclosed()
    cause = "a chart it names changed"
    assert cause not in (check_index(plain.replace("One.", "Edited."), "demo", plain) or "")
    assert cause in (check_index(linked.replace("One.", "Edited."), "demo", linked) or "")


def test_an_unreadable_related_chart_is_named_never_taken_for_one_with_no_issue() -> None:
    epic = _charts(charted(SOURCE, ROWS))[1]
    texts = {
        "demo": ("demo.md", charted(SOURCE, ROWS)),
        "ops": ("ops.md", _other(f"{REPO}#40")),
        "observe": ("observe.md", "no front matter\n"),
    }
    unreadable = charts_from(texts, closed=frozenset, specs=list)
    with pytest.raises(EpicError, match="cannot read epic observe"):
        disclosure(unreadable, epic, REPO)
    with pytest.raises(EpicError, match="cannot read epic observe"):
        recorded(unreadable, epic, {"L1": Disclosed("#40")}, REPO)
