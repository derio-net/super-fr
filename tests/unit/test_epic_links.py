"""`fr.epic.links`, the engine of relationships across charts (spec
2026-12-batch-epic-relationships R2-R6, R8), over in-memory charts and a counting port."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.epic.links import Charts, charts_from, document, held, lines, problems, view
from fr.epic.ready import OfflineIssues, State
from fr.epic.speclink import SpecLink, UnreadSpec

from tests.unit.epic_helpers import EPIC, charted


class Counting:
    """An `IssueStates` that counts every read."""

    def __init__(self, states: dict[str, State | None]) -> None:
        self.states = states
        self.reads: list[str] = []

    def state(self, ref: str) -> State | None:
        self.reads.append(ref)
        return self.states.get(ref)


def chart(rows: str = "", *, s1: str = "", s2: str = "") -> str:
    """The demo chart (S2 Needs S1; D1, D2) with *rows* and the issues of its children."""
    text = EPIC.replace("| S1 | first | |", f"| S1 | first | {s1} |").replace(
        "| S2 | second | |", f"| S2 | second | {s2} |"
    )
    return charted(text, rows) if rows else text


TRIAGE = """\
| L1 | part-of | | epic:ops | The overview explains the split. | |
| L2 | needs | S2 | epic:observe#S2 | Reads its observation contract. | D1 |
| L3 | related | | #1730 | Existing owner. | |
"""
OBSERVE = "| L1 | part-of | | epic:ops | Observation is one part. | |\n"


def fleet(*, observe: str | None = None, specs: tuple[SpecLink, ...] = (), **more: str) -> Charts:
    texts = {
        "ops": chart(),
        "triage": chart(TRIAGE, s2="#12"),
        "observe": chart(OBSERVE, s2="#22") if observe is None else observe,
        **more,
    }
    return charts_from(
        {s: (f"epics/{s}.md", t) for s, t in texts.items()}, closed=lambda: (), specs=lambda: specs
    )


def _state(charts: Charts, issues: Counting | OfflineIssues, link: str = "triage#L2") -> str | None:
    shown = view(charts, "triage", issues)
    return next(s.state for s in shown.links if s.link.id == link)


@pytest.mark.parametrize(
    ("states", "want"),
    [({"#22": "closed"}, "satisfied"), ({"#22": "open"}, "blocking"), ({}, "unknown")],
)
def test_a_binding_prerequisite_is_judged_by_its_issue(
    states: dict[str, State | None], want: str
) -> None:
    issues = Counting(states)
    assert _state(fleet(), issues) == want
    assert issues.reads.count("#22") == 1


def test_a_target_child_with_no_issue_is_delivered_by_an_archived_spec() -> None:
    no_issue = chart(OBSERVE)
    archived = (SpecLink(Path("x-design.md"), "observe", "S2", True),)
    assert _state(fleet(observe=no_issue), Counting({})) == "blocking"
    assert _state(fleet(observe=no_issue, specs=archived), Counting({})) == "satisfied"


def test_a_row_without_a_decision_is_proposed_and_reads_nothing() -> None:
    issues = Counting({"#22": "open"})
    charts = fleet(triage=chart(TRIAGE.replace(" D1 |", " |"), s2="#12"))
    assert _state(charts, issues) == "proposed"
    assert held(charts, "triage", "S2", issues) == []
    assert issues.reads == []


def test_any_decision_cell_binds() -> None:
    charts = fleet(triage=chart(TRIAGE.replace(" D1 |", " maybe |"), s2="#12"))
    assert _state(charts, Counting({"#22": "open"})) == "blocking"


@pytest.mark.parametrize(
    ("target", "observe", "cause"),
    [
        ("epic:observe#S2", "no front matter\n", "chart observe cannot be read"),
        ("epic:observe#S9", None, "chart observe has no S9"),
        ("epic:gone#S1", None, "there is no chart gone"),
    ],
)
def test_a_target_that_cannot_be_judged_is_unknown_and_holds(
    target: str, observe: str | None, cause: str
) -> None:
    rows = TRIAGE.replace("epic:observe#S2", target)
    charts = fleet(observe=observe, triage=chart(rows, s2="#12"))
    issues = Counting({"#22": "closed"})
    assert _state(charts, issues) == "unknown"
    [reason] = held(charts, "triage", "S2", issues)
    assert reason.startswith("L2: S2 needs") and cause in reason


def test_offline_every_issue_is_unknown() -> None:
    assert _state(fleet(), OfflineIssues()) == "unknown"


def test_only_prerequisites_are_read_and_each_issue_once() -> None:
    rows = TRIAGE + "| L4 | needs | S1 | epic:observe#S2 | Also. | D2 |\n"
    charts = fleet(triage=chart(rows, s1="#11", s2="#12"))
    issues = Counting({"#22": "open"})
    shown = view(charts, "triage", issues)
    assert {s.link.id: s.state for s in shown.links if s.link.kind == "needs"} == {
        "triage#L2": "blocking",
        "triage#L4": "blocking",
        "triage#S2>S1": "unknown",
    }
    assert sorted(issues.reads) == ["#11", "#22"], "the related #1730 is never read"


def test_readiness_holds_only_the_child_the_row_names() -> None:
    issues = Counting({"#22": "open"})
    [reason] = held(fleet(), "triage", "S2", issues)
    assert "observe#S2" in reason and "Reads its observation contract." in reason
    assert held(fleet(), "triage", "S1", issues) == []
    assert held(fleet(), "triage", "S2", Counting({"#22": "closed"})) == []


@pytest.mark.parametrize(
    ("source", "target", "holds"),
    [
        ("", "epic:observe#S2", ("S1", "S2")),
        ("first", "epic:observe#S2", ("S1", "S2")),
        ("S2", "epic:observe", ("S2",)),
        ("S2", "observe#S2", ("S2",)),
        ("S2", "#22", ("S2",)),
        ("S9", "#22", ("S1", "S2")),
    ],
)
def test_a_binding_row_with_malformed_ends_holds_the_children_it_may_name(
    source: str, target: str, holds: tuple[str, ...]
) -> None:
    """A From that is a child of the chart names the one held, whatever To holds; any other
    From, an id the chart lacks included, may name every child."""
    rows = f"| L1 | needs | {source} | {target} | Malformed. | D1 |\n"
    charts = fleet(triage=chart(rows))
    for child in ("S1", "S2"):
        reasons = held(charts, "triage", child, Counting({"#22": "closed"}))
        if child in holds:
            [reason] = reasons
            assert reason.startswith(f"L1: {child} needs") and "unknown" not in reason
        else:
            assert reasons == []


def test_a_binding_row_from_a_child_the_chart_lacks_holds_every_child() -> None:
    row = "| L1 | needs | S9 | epic:observe#S2 | A mistyped From. | D1 |\n"
    charts = fleet(triage=chart(row))
    for child in ("S1", "S2"):
        [reason] = held(charts, "triage", child, Counting({"#22": "open"}))
        assert reason.startswith(f"L1: {child} needs observe#S2")


def test_each_chart_sees_its_overview_siblings_parts_dependents_and_related() -> None:
    issues = OfflineIssues()
    triage = view(fleet(), "triage", issues).groups
    assert [s.link.id for s in triage["overview"]] == ["triage#L1"]
    assert [s.link.id for s in triage["siblings"]] == ["observe#L1"]
    assert [s.link.id for s in triage["prerequisites"]] == ["triage#L2"]
    assert [s.link.id for s in triage["related"]] == ["triage#L3"]
    assert triage["parts"] == triage["dependents"] == []
    observe = view(fleet(), "observe", issues).groups
    assert [s.link.id for s in observe["dependents"]] == ["triage#L2"]
    assert [s.link.id for s in observe["siblings"]] == ["triage#L1"]
    ops = view(fleet(), "ops", issues).groups
    assert [s.link.id for s in ops["parts"]] == ["observe#L1", "triage#L1"]
    assert ops["overview"] == ops["siblings"] == []


def _codes(charts: Charts, slug: str) -> list[str]:
    return [code for code, _ in problems(charts, slug)]


A_TO_B = "| L1 | needs | S1 | epic:b#S1 | B first. | D1 |\n"


def test_a_cycle_through_two_charts_fails_both() -> None:
    charts = fleet(a=chart(A_TO_B), b=chart("| L1 | needs | S1 | epic:a#S1 | A first. | D1 |\n"))
    for slug in ("a", "b"):
        [(code, message)] = problems(charts, slug)
        assert code == "relationship-cycle"
        assert "a#S1" in message and "b#S1" in message and "a#L1" in message
    assert problems(charts, "triage") == []


def test_a_cycle_through_three_charts_and_same_chart_needs() -> None:
    three = fleet(
        a=chart(A_TO_B),
        b=chart("| L1 | needs | S1 | epic:c#S1 | C first. | D1 |\n"),
        c=chart("| L1 | needs | S1 | epic:a#S1 | A first. | D1 |\n"),
    )
    assert all(_codes(three, s) == ["relationship-cycle"] for s in "abc")
    # a#S1 -> b#S2, which Needs b#S1 in its own chart, which binds a#S1
    within = fleet(
        a=chart("| L1 | needs | S1 | epic:b#S2 | B second. | D1 |\n"),
        b=chart("| L1 | needs | S1 | epic:a#S1 | A first. | D1 |\n"),
    )
    [(_, message)] = problems(within, "b")
    assert "b#S2" in message and "b#S1" in message


def test_a_suggestion_takes_part_in_no_cycle() -> None:
    charts = fleet(a=chart(A_TO_B), b=chart("| L1 | needs | S1 | epic:a#S1 | A first. | |\n"))
    assert problems(charts, "a") == problems(charts, "b") == []


def test_a_cycle_of_overviews() -> None:
    charts = fleet(
        a=chart("| L1 | part-of | | epic:b | B holds it. | |\n"),
        b=chart("| L1 | part-of | | epic:a | A holds it. | |\n"),
    )
    [(code, message)] = problems(charts, "a")
    assert code == "overview-cycle" and "a#L1" in message and "b#L1" in message
    assert _codes(charts, "triage") == []


@pytest.mark.parametrize(
    ("target", "observe", "code"),
    [
        ("epic:gone#S1", None, "relationship-target-missing"),
        ("epic:observe#S9", None, "relationship-child-missing"),
        ("epic:observe#S2", "no front matter\n", "relationship-target-unreadable"),
    ],
)
def test_a_broken_reference_names_its_row(target: str, observe: str | None, code: str) -> None:
    rows = TRIAGE.replace("epic:observe#S2", target)
    charts = fleet(observe=observe, triage=chart(rows, s2="#12"))
    [(got, message)] = problems(charts, "triage")
    lines = chart(rows, s2="#12").splitlines()
    line = next(i for i, ln in enumerate(lines, start=1) if ln.startswith("| L2 "))
    assert got == code and message.startswith(f"line {line}: L2 ")


def test_a_chart_that_lacks_a_child_another_chart_names_is_refused() -> None:
    without = chart(OBSERVE, s2="#22").replace("| S2 | second | #22 | S1 | The second. |\n", "")
    charts = fleet(observe=without)
    assert ("relationship-named-child-missing") in _codes(charts, "observe")
    [(_, message)] = [
        p for p in problems(charts, "observe") if p[0].endswith("named-child-missing")
    ]
    assert "triage#L2" in message and "observe#S2" in message


def test_an_unrelated_unreadable_chart_is_listed_but_no_problem() -> None:
    charts = fleet(broken="no front matter\n")
    assert problems(charts, "triage") == []
    assert [u for u, _ in view(charts, "triage", OfflineIssues()).unread] == ["broken"]
    assert document(charts, view(charts, None, OfflineIssues()))["unread"][0]["slug"] == "broken"


def test_links_shows_a_row_whose_to_does_not_parse_and_rows_that_share_an_id() -> None:
    rows = TRIAGE + (
        "| L4 | needs | S1 | observe#S2 | A typo. | D2 |\n"
        "| L3 | needs | S1 | epic:observe#S1 | Same id. | |\n"
    )
    charts = fleet(triage=chart(rows, s2="#12"))
    shown = view(charts, "triage", OfflineIssues())
    pre = [(s.link.id, s.link.kind, s.state) for s in shown.groups["prerequisites"]]
    assert pre == [
        ("triage#L2", "needs", "unknown"),
        ("triage#L4", "needs", "unknown"),
        ("triage#L3", "needs", "proposed"),
    ]
    assert [(s.link.id, s.link.kind) for s in shown.groups["related"]] == [("triage#L3", "related")]
    [typo] = [d for d in document(charts, shown)["links"] if d["id"] == "triage#L4"]
    assert typo["to"] == {"epic": None, "child": None, "issue": None, "raw": "observe#S2"}
    assert typo["state"] == "unknown"
    text = "\n".join(lines(charts, shown))
    assert "  triage#L4: triage#S1 needs observe#S2 [unknown] — A typo." in text


def test_specs_and_closed_records_are_read_only_when_a_judgement_needs_them() -> None:
    asked: list[str] = []

    def specs() -> tuple[SpecLink, ...]:
        asked.append("specs")
        return ()

    def closed() -> tuple[str, ...]:
        asked.append("closed")
        return ()

    texts = {
        "ops": chart(s1="#1", s2="#2"),
        "triage": chart(TRIAGE, s1="#11", s2="#12"),
        "observe": chart(OBSERVE, s1="#21", s2="#22"),
    }
    charts = charts_from(
        {s: (f"epics/{s}.md", t) for s, t in texts.items()}, closed=closed, specs=specs
    )
    assert held(charts, "triage", "S2", Counting({"#22": "open"})) != []
    assert problems(charts, "triage") == []
    assert asked == [], "every target has an issue and nothing asks which chart is closed"
    held(charts, "observe", "S2", Counting({}))
    view(charts, None, OfflineIssues())
    assert asked == ["closed"]
    no_issue = {**texts, "observe": chart(OBSERVE, s1="#21")}
    charts = charts_from(
        {s: (f"epics/{s}.md", t) for s, t in no_issue.items()}, closed=closed, specs=specs
    )
    held(charts, "triage", "S2", Counting({}))
    held(charts, "triage", "S2", Counting({}))
    assert asked == ["closed", "specs"]


def test_an_unreadable_archived_spec_leaves_a_target_with_no_issue_unknown() -> None:
    texts = {"ops": chart(), "triage": chart(TRIAGE, s2="#12"), "observe": chart(OBSERVE)}
    broken = UnreadSpec("2026-10-01-broken", "line 2: not a date", True, Path("broken.md"))
    charts = charts_from(
        {s: (f"epics/{s}.md", t) for s, t in texts.items()},
        closed=lambda: (),
        specs=lambda: (),
        unread_specs=lambda: (broken,),
    )
    assert _state(charts, Counting({})) == "unknown"
    assert "cannot read archived spec 2026-10-01-broken (line 2: not a date)" in "\n".join(
        lines(charts, view(charts, "triage", Counting({})))
    )
    reasons = held(charts, "triage", "S2", Counting({}))
    assert reasons and "2026-10-01-broken" in reasons[0]


def test_a_part_of_or_related_row_with_a_decision_holds_nothing() -> None:
    rows = (
        "| L1 | part-of | | epic:ops | The overview. | D1 |\n"
        "| L2 | related | | epic:observe#S2 | Near it. | D2 |\n"
    )
    charts = fleet(triage=chart(rows, s2="#12"))
    assert held(charts, "triage", "S1", Counting({})) == []
    assert held(charts, "triage", "S2", Counting({})) == []


def test_a_related_row_is_shown_on_the_chart_it_names() -> None:
    rows = TRIAGE + "| L4 | related | | epic:observe#S1 | Near its first part. | |\n"
    charts = fleet(triage=chart(rows, s2="#12"))
    shown = view(charts, "observe", OfflineIssues())
    assert [s.link.id for s in shown.groups["related"]] == ["triage#L4"]
