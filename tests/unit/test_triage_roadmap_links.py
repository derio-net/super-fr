"""What each initiative waits on and what waits on it (spec 2027-01-batch-roadmap-lifecycle
R9-R14, R17): `fr.triage.roadmap_links.dependencies` over charts, published indexes and the
facts, and the walk of downstream impact (R12)."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.epic.links import UNREAD_SPECS, Chart, Charts, charts_from, held
from fr.epic.model import SubFeature
from fr.epic.speclink import SpecLink, UnreadSpec
from fr.triage.charts import NO_CLONE, RepoCharts
from fr.triage.epics import EpicRelationships, FactStates
from fr.triage.lifecycle import Lifecycle, workstreams
from fr.triage.model import (
    Batch,
    DispatchEvent,
    EpicIndex,
    EpicLink,
    EpicSubFeature,
    Facts,
    Issue,
    Judgements,
    NativeParent,
    PullRequest,
)
from fr.triage.roadmap import Initiative, initiatives
from fr.triage.roadmap_links import (
    FILTER,
    NO_ISSUE,
    UNDISCLOSED,
    Card,
    Dep,
    End,
    Graph,
    Impact,
    Links,
    Reached,
    dependencies,
)
from fr.triage.roadmap_render import render_roadmap
from fr.triage.roadmap_sections import dependencies as render_dependencies

from tests.unit.epic_helpers import EPIC, charted
from tests.unit.node_dom import needs_node
from tests.unit.test_triage_roadmap_render import _card, _main, _text
from tests.unit.test_triage_roadmap_sections import _run

REPO = "team/product"
OTHER = "team/tools"
AT = "2027-01-01T10:00:00+00:00"
BRANCH = "2026-12-30T09:00:00+00:00"
NOW = datetime(2027, 1, 2, 9, 30, tzinfo=UTC)
VIEWER = "operator"


def chart(
    rows: str = "", *, s1: str = "", s2: str = "", issue: str | None = None, needs: bool = True
) -> str:
    """The demo chart (D1 "One.", D2 "Two."; S2 Needs S1 unless not *needs*) with *rows* and
    the issues of its children."""
    text = EPIC.replace("| S1 | first | |", f"| S1 | first | {s1} |").replace(
        "| S2 | second | |", f"| S2 | second | {s2} |"
    )
    if not needs:
        text = text.replace(f"| S2 | second | {s2} | S1 |", f"| S2 | second | {s2} | |")
    if issue is not None:
        text = text.replace("fr_schema: 1", f"fr_schema: 1\nissue: '{issue}'")
    return charted(text, rows) if rows else text


def _issue(
    n: int, state: str = "open", repo: str = REPO, prs: tuple[PullRequest, ...] = ()
) -> Issue:
    return Issue(
        repo=repo, number=n, title=f"Work {n}", state=state, prs=list(prs),
        url=f"https://github.com/{repo}/issues/{n}",
    )  # fmt: skip


def _gated(n: int, labels: list[str]) -> PullRequest:
    return PullRequest(
        repo=REPO, number=n, title=f"PR {n}", state="MERGED", is_draft=False,
        url=f"https://github.com/{REPO}/pull/{n}", labels=labels,
    )  # fmt: skip


def _read(
    texts: dict[str, str],
    *,
    closed: frozenset[str] = frozenset(),
    specs: tuple[SpecLink, ...] = (),
    unread_specs: tuple[UnreadSpec, ...] = (),
) -> Charts:
    return charts_from(
        {s: (f"epic:{s}", t) for s, t in texts.items()}, closed=lambda: closed,
        specs=lambda: specs, unread_specs=lambda: unread_specs,
    )  # fmt: skip


@dataclass
class Scope:
    facts: Facts
    found: list[Initiative]
    links: Links
    charts: dict[str, RepoCharts]
    judged: Judgements
    lifecycles: Mapping[str, Lifecycle]

    def page(self) -> str:
        return render_roadmap(
            self.facts, self.judged, self.found, self.charts, lifecycles=self.lifecycles,
            links=self.links, rendered_at=NOW,
        )  # fmt: skip

    def dep(self, link: str) -> Dep:
        found = [d for d in self.links.deps if d.link == link]
        assert len(found) == 1, (link, [d.link for d in self.links.deps])
        return found[0]

    def card(self, slug: str) -> Card:
        return self.links.cards[f"initiative-product-{slug}"]


def scope(
    texts: dict[str, str] | None,
    issues: dict[int, str] | list[Issue],
    *,
    features: tuple[dict[str, object], ...] = (),
    batches: tuple[Batch, ...] = (),
    epics: dict[str, EpicIndex] | None = None,
    repos: tuple[str, ...] = (REPO,),
    parked: tuple[int, ...] = (),
    schema: int | None = None,
    batch_prs: tuple[PullRequest, ...] = (),
    **read: object,
) -> Scope:
    """*texts* the charts of REPO at its branch, `None` for a repo with no clone; *issues*
    states by number, or the issues; *epics* the published indexes by `owner/repo#n`."""
    listed = [_issue(n, s) for n, s in issues.items()] if isinstance(issues, dict) else issues
    facts = Facts(
        scope=REPO, kind="repo" if len(repos) == 1 else "group", collected_at=AT,
        repos=list(repos), issues=listed, epics=epics or {}, batch_prs=list(batch_prs),
        viewer=VIEWER,
    )  # fmt: skip
    if schema is not None:
        facts = facts.model_copy(update={"schema_": schema})
    charts = {repo: RepoCharts(unread=NO_CLONE) for repo in repos}
    if texts is not None:
        charts[REPO] = RepoCharts(_read(texts, **read), BRANCH)  # type: ignore[arg-type]
    judged = Judgements.model_validate(
        {"schema": 23, "tiers": [{"n": 1, "title": "Now"}],
         "issues": {**{k: {"tier": 1} for b in batches for k in b.ids},
                    **{f"product#{n}": {"tier": 1, "kind": "parked", "detail": "later"}
                       for n in parked}},
         "features": [{"rank": 1, "title": "Entry", **f} for f in features],
         "batches": [b.model_dump(mode="json") for b in batches]}
    )  # fmt: skip
    found = initiatives(facts, judged, charts)
    lcs = workstreams(found, facts, charts)
    links = dependencies(found, facts, charts, lcs, batches=judged.batches)
    return Scope(facts, found, links, charts, judged, lcs)


TRIAGE = """\
| L1 | part-of | | epic:ops | The overview explains the split. | |
| L2 | needs | S2 | epic:observe#S2 | Reads its observation contract. | D1 |
| L3 | related | | #1730 | Existing owner. | |
| L4 | needs | S1 | epic:observe#S1 | Might reuse its probe. | |
"""
OBSERVE = "| L1 | part-of | | epic:ops | Observation is one part. | |\n"


def fleet(**more: str) -> dict[str, str]:
    return {
        "ops": chart(needs=False),
        "triage": chart(TRIAGE, s1="#11", s2="#12"),
        "observe": chart(OBSERVE, s1="#21", s2="#22"),
        **more,
    }


OPEN = {11: "open", 12: "open", 21: "open", 22: "open"}


# ------------------------------------------------------------ over charts (R9-R11, R14)


@pytest.mark.parametrize(("state", "want"), [("open", "blocking"), ("closed", "satisfied")])
def test_a_needs_within_a_chart_is_a_prerequisite_the_chart_s_needs_declares(
    state: str, want: str
) -> None:
    got = scope(fleet(), {**OPEN, 11: state})
    dep = got.dep("triage#S2>S1")
    assert (dep.group, dep.declared, dep.state) == ("waits", "needs", want)
    assert dep.dependent.key == f"{REPO}#12" and dep.prerequisite.key == f"{REPO}#11"
    assert dep.reason is None and dep.decision is None
    assert [d.link for _, d in got.card("triage").waits_on].count("triage#S2>S1") == 1
    assert "triage#S2>S1" not in [d.link for d in got.card("triage").waiting], "never twice"


@pytest.mark.parametrize(
    ("issues", "want", "cause"),
    [
        ({**OPEN, 22: "closed"}, "satisfied", "it is delivered"),
        (OPEN, "blocking", "it is not delivered"),
        ({11: "open", 12: "open", 21: "open"}, "unknown", "cannot read #22"),
    ],
)
def test_a_confirmed_link_across_charts_is_satisfied_blocking_or_unknown(
    issues: dict[int, str], want: str, cause: str
) -> None:
    got = scope(fleet(), issues)
    dep = got.dep("triage#L2")
    assert (dep.group, dep.state) == ("waits", want) and cause in dep.cause
    assert dep.dependent.owner == "initiative-product-triage"
    assert dep.prerequisite.owner == "initiative-product-observe"
    assert dep in [d for _, d in got.card("triage").waits_on]
    assert dep in got.card("observe").waiting


@pytest.mark.parametrize(
    ("target", "observe", "cause"),
    [
        ("epic:observe#S2", "no front matter\n", "chart observe cannot be read"),
        ("epic:observe#S9", None, "chart observe has no S9"),
        ("epic:gone#S1", None, "there is no chart gone"),
    ],
)
def test_a_target_that_cannot_be_read_is_unknown_with_its_reason_never_satisfied(
    target: str, observe: str | None, cause: str
) -> None:
    texts = fleet(triage=chart(TRIAGE.replace("epic:observe#S2", target), s1="#11", s2="#12"))
    if observe is not None:
        texts["observe"] = observe
    dep = scope(texts, {**OPEN, 22: "closed"}).dep("triage#L2")
    assert dep.state == "unknown" and cause in dep.cause
    if target == "epic:gone#S1":
        assert dep.prerequisite.owner is None and dep.prerequisite.cards == ()


@pytest.mark.parametrize(
    ("specs", "unread", "want"),
    [
        ((SpecLink(Path("x-design.md"), "observe", "S2", True),), (), "satisfied"),
        ((), (), "blocking"),
        ((), (UnreadSpec("old", "cannot be parsed", True, Path()),), "unknown"),
    ],
)
def test_a_target_with_no_issue_is_delivered_by_an_archived_spec_or_unknown_when_unread(
    specs: tuple[SpecLink, ...], unread: tuple[UnreadSpec, ...], want: str
) -> None:
    texts = fleet(observe=chart(OBSERVE, s1="#21"))
    got = scope(texts, OPEN, specs=specs, unread_specs=unread)
    dep = got.dep("triage#L2")
    assert dep.state == want
    assert dep.prerequisite.key == f"{REPO}:observe#S2"
    if want == "unknown":
        assert dep.cause.startswith(UNREAD_SPECS)


def test_a_suggestion_stands_apart_on_both_cards_and_never_waits() -> None:
    got = scope(fleet(), OPEN)
    dep = got.dep("triage#L4")
    assert (dep.group, dep.state, dep.cause) == ("suggested", "proposed", "a suggestion")
    assert got.card("triage").suggested == ((dep.id, dep),)
    assert got.card("observe").suggested == (("", dep),)
    assert dep not in [d for _, d in got.card("triage").waits_on]
    assert dep not in got.card("observe").waiting
    assert (
        "suggested" in got.card("triage").values() and "suggested" in got.card("observe").values()
    )


def test_a_closed_chart_keeps_its_links_both_ways() -> None:
    back = "| L2 | needs | S1 | epic:triage#S1 | Calibrates on triage. | D2 |\n"
    texts = fleet(observe=chart(OBSERVE + back, s1="#21", s2="#22"))
    got = scope(texts, OPEN, closed=frozenset({"observe"}))
    assert got.dep("observe#L2").dependent.owner == "initiative-product-observe"
    assert got.dep("triage#L2").prerequisite.owner == "initiative-product-observe"


def test_the_overview_and_related_work_stand_apart_and_no_wave_batch_or_overview_links() -> None:
    batches = (
        Batch(id="a", title="a", ids=["product#11"], wave=1),
        Batch(id="b", title="b", ids=["product#21"], wave=1, after=["a"]),
    )
    got = scope(fleet(), OPEN, batches=batches)
    triage = got.card("triage")
    [overview] = triage.overview
    assert overview.prerequisite.owner == "initiative-product-ops" and overview.state is None
    assert [d.prerequisite.label for d in triage.related] == ["product#1730"]
    assert [d.link for d in got.card("observe").overview] == ["observe#L1"]
    assert got.card("ops").waits_on == () and got.card("ops").waiting == ()
    between = {
        d.link for d in got.links.deps
        if {d.dependent.owner, d.prerequisite.owner}
        == {"initiative-product-triage", "initiative-product-observe"}
    }  # fmt: skip
    assert between == {"triage#L2", "triage#L4"}, "the shared overview, wave and order add none"
    assert all(d.group == "overview" for d in got.links.deps if d.link.endswith("#L1"))


def test_each_link_carries_its_evidence_and_the_stage_of_both_ends() -> None:
    issues = [_issue(11), _issue(12), _issue(21),
              _issue(22, "closed", prs=(_gated(122, ["gate:tester"]),))]  # fmt: skip
    got = scope(fleet(), issues)
    dep = got.dep("triage#L2")
    assert dep.reason == "Reads its observation contract." and dep.decision == ("D1", "One.")
    assert (dep.declared, dep.where, dep.at) == ("row", "chart triage", BRANCH)
    assert dep.dependent.stream is not None and dep.dependent.stream.stage == "planned"
    assert dep.prerequisite.stream is not None and dep.prerequisite.stream.stage == "merged"
    assert dep.owes == ("its work still owes verification: gate:tester is still owed (#122)",)
    assert got.dep("triage#L4").reason == "Might reuse its probe."


@pytest.mark.parametrize("closed", [(), (21,), (22,), (21, 22), (11, 21)])
def test_the_state_agrees_with_fr_epic_check(closed: tuple[int, ...]) -> None:
    both = "| L5 | needs | S1 | epic:observe#S1 | Shares a probe. | D2 |\n"
    texts = fleet(triage=chart(TRIAGE + both, s1="#11", s2="#12"))
    got = scope(texts, {n: "closed" if n in closed else "open" for n in OPEN})
    read = got.charts[REPO].charts
    assert read is not None
    port = FactStates(EpicRelationships(got.facts, got.charts), REPO)
    for child in ("S1", "S2"):
        rows = [
            d for d in got.links.deps
            if d.declared == "row" and d.group == "waits" and d.dependent.label == f"triage#{child}"
        ]  # fmt: skip
        holds = bool(held(read, "triage", child, port))
        assert holds == any(d.state != "satisfied" for d in rows), (child, closed)


def test_a_repo_named_with_capitals_finds_its_charts_issues_and_owners() -> None:
    repo = "Team/Product"
    facts = Facts(
        scope=repo, kind="repo", collected_at=AT, repos=[repo],
        issues=[_issue(n, s, repo=repo) for n, s in {**OPEN, 22: "closed"}.items()],
    )  # fmt: skip
    charts = {repo: RepoCharts(_read(fleet()), BRANCH)}
    found = initiatives(facts, Judgements.model_validate({"schema": 23, "tiers": []}), charts)
    links = dependencies(found, facts, charts, workstreams(found, facts, charts))
    [dep] = [d for d in links.deps if d.link == "triage#L2"]
    assert dep.state == "satisfied" and dep.prerequisite.stream is not None
    assert dep.dependent.owner == "initiative-product-triage"
    assert dep.prerequisite.owner == "initiative-product-observe"


# ------------------------------------------------------------ over indexes (R11, R13)


def _index(
    slug: str, rows: list[tuple[str, int | None, list[str]]], links: list[dict]
) -> EpicIndex:  # type: ignore[type-arg]
    return EpicIndex(
        slug=slug,
        sub_features=[
            EpicSubFeature(id=sid, issue=f"#{n}" if n else None, needs=needs)
            for sid, n, needs in rows
        ],
        links=[EpicLink.model_validate(link) for link in links],
    )  # fmt: skip


def _link(
    lid: str,
    kind: str,
    source: str | None,
    binding: bool,
    epic: str | None = None,
    child: str | None = None,
    issue: str | None = None,
) -> dict:  # type: ignore[type-arg]
    return {"id": lid, "kind": kind, "from": source, "binding": binding, "epic": epic,
            "child": child, "issue": issue}  # fmt: skip


TRIAGE_INDEX = _index(
    "triage",
    [("S1", 11, []), ("S2", 12, ["S1"]), ("S3", None, []), ("S4", 14, ["S3"])],
    [
        _link("L1", "part-of", None, False, "#30"),
        _link("L2", "needs", "S2", True, "#20", "S2", "#22"),
        _link("L3", "related", None, False, issue="#1730"),
        _link("L4", "needs", "S1", False, "#20", "S1", "#21"),
        _link("L5", "needs", "S2", True),
        _link("L6", "needs", "S1", True, "#20", "S3"),
    ],
)
OBSERVE_INDEX = _index("observe", [("S1", 21, []), ("S2", 22, []), ("S3", None, [])], [])
INDEX_ISSUES = {10: "open", 11: "open", 12: "open", 14: "open", 20: "open", 21: "closed",
                22: "closed", 30: "open"}  # fmt: skip
EPICS = {f"{REPO}#10": TRIAGE_INDEX, f"{REPO}#20": OBSERVE_INDEX}


def test_with_no_chart_read_the_index_gives_every_row_and_says_what_it_cannot() -> None:
    got = scope(None, INDEX_ISSUES, epics=EPICS)
    triage = got.card("triage")
    assert triage.index == "product#10" and triage.unread == ()
    made = {d.link: d for d in got.links.deps if d.where == "the published index on product#10"}
    assert set(made) == {f"product#10 {x}" for x in
                         ("S2>S1", "S4>S3", "L1", "L2", "L3", "L4", "L5", "L6")}  # fmt: skip
    assert all(d.reason is None and d.decision is None for d in made.values())
    assert {d.declared for d in made.values()} == {"index", "index-needs"}
    assert (made["product#10 L2"].group, made["product#10 L2"].state) == ("waits", "satisfied")
    assert made["product#10 L2"].prerequisite.owner == "initiative-product-observe"
    assert (made["product#10 L4"].group, made["product#10 L4"].state) == ("suggested", "proposed")
    undisclosed = made["product#10 L5"]
    assert (undisclosed.state, undisclosed.cause) == ("unknown", UNDISCLOSED)
    assert undisclosed.prerequisite.owner is None
    no_issue = made["product#10 L6"]
    assert no_issue.state == "unknown" and no_issue.cause == f"S3 of product#20 {NO_ISSUE}"
    assert no_issue.prerequisite.key == f"{REPO}:observe#S3"
    within = made["product#10 S4>S3"]
    assert within.state == "unknown" and within.cause == f"S3 {NO_ISSUE}"
    assert made["product#10 S2>S1"].state == "blocking"
    assert [d.prerequisite.label for d in triage.overview] == ["epic product#30"]
    assert [d.prerequisite.label for d in triage.related] == ["product#1730"]
    assert [d.link for d in got.card("observe").waiting] == ["product#10 L6", "product#10 L2"]


def test_a_chart_that_was_read_wins_over_its_index_with_no_link_twice() -> None:
    texts = fleet(
        triage=chart(TRIAGE, s1="#11", s2="#12", issue="#10"),
        observe=chart(OBSERVE, s1="#21", s2="#22", issue="#20"),
    )
    got = scope(texts, INDEX_ISSUES, epics=EPICS)
    assert all(d.where.startswith("chart ") for d in got.links.deps)
    links = [d.link for d in got.links.deps]
    assert len(links) == len(set(links)) and got.card("triage").index is None


def test_a_repo_with_no_clone_in_a_scope_of_two_reads_its_indexes() -> None:
    tools = _index("tools", [("S1", 5, [])], [_link("L1", "needs", "S1", True, "#6", "S1", "#7")])
    gear = _index("gear", [("S1", 7, [])], [])
    issues = [*(_issue(n, s) for n, s in OPEN.items()),
              *(_issue(n, "open", OTHER) for n in (4, 5, 6, 7))]  # fmt: skip
    got = scope(
        fleet(), issues, repos=(REPO, OTHER), epics={f"{OTHER}#4": tools, f"{OTHER}#6": gear}
    )
    dep = got.dep("tools#4 L1")
    assert dep.state == "blocking" and dep.dependent.key == f"{OTHER}#5"
    assert dep.prerequisite.key == f"{OTHER}#7"
    assert got.links.cards[dep.dependent.owner or ""].index == "tools#4"
    assert got.dep("triage#L2").where == "chart triage", "the clone's charts are still read"


def test_an_epic_whose_chart_and_index_were_not_read_says_why() -> None:
    got = scope(None, {10: "open"}, features=({"epic": "product#10"},))
    [card] = got.links.cards.values()
    assert card.index is None
    assert card.unread == (f"the charts of {REPO} were not read: {NO_CLONE}",)
    held_chart = scope(
        {"other": chart()}, {10: "open"}, features=({"chart": "product:gone"},)
    ).card("gone")
    assert held_chart.unread == (f"there is no chart gone in {REPO}",)


# ------------------------------------------------------------ downstream impact (R12)

NEEDS = "| L{n} | needs | S{s} | epic:{to} | Needs it. | D1 |\n"


def _chain_chart(issue: int, rows: list[tuple[str, str]] | None = None, s2: str = "") -> str:
    """A chart whose S1 is *issue* and whose rows are (From, To) binding needs."""
    text = "".join(NEEDS.format(n=n, s=s[1:], to=to) for n, (s, to) in enumerate(rows or [], 1))
    return chart(text, s1=f"#{issue}", s2=s2, needs=False)


def _names(reached: object) -> list[tuple[str, bool]]:
    return [(r.end.key.rpartition("#")[2], r.direct) for r in reached]  # type: ignore[attr-defined]


IMPACT = {
    "a": _chain_chart(1, s2="#98"),
    "b": _chain_chart(2, [("S1", "a#S1")]),
    "c": _chain_chart(3, [("S1", "b#S1"), ("S2", "a#S1")], s2="#4"),
    "d": _chain_chart(5, [("S1", "a#S1")]),
    "g": chart("| L1 | needs | S1 | epic:a#S1 | Maybe. | |\n", s1="#9", needs=False),
    "h": _chain_chart(10, [("S1", "a#S2")]),
    "i": _chain_chart(15, [("S1", "h#S1"), ("S1", "c#S2")]),
}
IMPACT_ISSUES = {1: "open", 2: "open", 3: "open", 4: "open", 5: "closed", 9: "open",
                 10: "open", 15: "open"}  # fmt: skip


def test_impact_counts_direct_and_indirect_dependents_once_and_names_their_initiatives() -> None:
    got = scope(IMPACT, IMPACT_ISSUES)
    impact = got.card("a").impact
    assert sorted(_names(impact.waiting)) == [("15", False), ("2", True), ("3", False), ("4", True)]
    assert impact.direct == 2
    assert impact.initiatives == (
        "initiative-product-b",
        "initiative-product-c",
        "initiative-product-i",
    )
    assert _names(impact.unknown) == [("10", True)], "only through a link of unknown state"
    assert sorted(_names(got.card("b").impact.waiting)) == [("3", True)]
    assert got.card("c").impact.waiting[0].end.key == f"{REPO}#15"
    assert "waited-on" in got.card("a").values() and "waited-on" not in got.card("d").values()


def test_finished_dependents_and_satisfied_or_suggested_links_are_left_out() -> None:
    got = scope(IMPACT, {**IMPACT_ISSUES, 2: "closed"})
    keys = {r.end.key for r in got.card("a").impact.waiting}
    assert f"{REPO}#5" not in keys, "a finished dependent"
    assert f"{REPO}#9" not in keys, "a suggestion"
    assert f"{REPO}#2" not in keys, "b's work is finished"
    assert f"{REPO}#3" not in keys, "and the link to it satisfied, so nothing walks through it"
    assert got.card("b").impact.waiting == ()


def test_a_cycle_ends_the_walk_and_never_counts_the_start() -> None:
    texts = {
        "a": _chain_chart(1, [("S1", "b#S1")]),
        "b": _chain_chart(2, [("S1", "c#S1")]),
        "c": _chain_chart(3, [("S1", "a#S1")]),
    }
    got = scope(texts, {1: "open", 2: "open", 3: "open"})
    assert sorted(_names(got.card("a").impact.waiting)) == [("2", False), ("3", True)]


def test_a_walk_takes_each_link_at_most_twice_on_a_long_chain() -> None:
    n = 5000
    graph = Graph([(f"w{i}", f"w{i + 1}", True) for i in range(n)], finished=())
    walk = graph.walk(["w0"])
    assert len(walk.waiting) == n and walk.unknown == {}
    assert graph.steps <= 2 * n
    one = Graph([(f"w{i}", f"w{i + 1}", True) for i in range(n)], finished=())
    one.walk([f"w{n - 1}"])
    assert one.steps <= 2, "a walk from the end takes only its own link"


def test_a_long_chain_of_charts_builds_with_no_recursion() -> None:
    n = 400
    texts = {"c0": _chain_chart(1)}
    texts |= {f"c{i}": _chain_chart(i + 1, [("S1", f"c{i - 1}#S1")]) for i in range(1, n)}
    got = scope(texts, {i: "open" for i in range(1, n + 1)})
    assert len(got.links.cards["initiative-product-c0"].impact.waiting) == n - 1
    walks = got.links.graph.steps
    assert walks <= 2 * n * n, "one walk per card, each linear in the links"


# ------------------------------------------------------------ on the page (R9-R16)

MORE = """\
| L5 | needs | S1 | epic:observe#S1 | Shares a probe. | D2 |
| L6 | needs | S2 | epic:gone#S1 | Waits on a chart nobody wrote. | D1 |
"""


def _cards() -> Scope:
    """triage waits on observe#S2 (blocking), observe#S1 (satisfied), a chart that is not there
    (unknown) and its own S1 (blocking), and suggests observe#S1."""
    texts = fleet(triage=chart(TRIAGE + MORE, s1="#11", s2="#12"))
    return scope(texts, {**OPEN, 21: "closed"})


def _ids(page: str) -> list[str]:
    return re.findall(r'\sid="([^"]+)"', page)


def test_a_card_lists_blocking_and_unknown_first_and_satisfied_ones_behind_a_control() -> None:
    got = _cards()
    card = _card(got.page(), "initiative-product-triage")
    waits = card.split("<h5>Waits on</h5>", 1)[1].split("<h5>", 1)[0]
    shown, _, folded = waits.partition('<details id="initiative-product-triage-satisfied"')
    order = [got.dep(f"triage#{x}").id for x in ("L2", "S2>S1", "L6")]
    assert [i for i in re.findall(r'<li id="([^"]+)"', shown)] == order
    assert re.findall(r'<li id="([^"]+)"', folded) == [got.dep("triage#L5").id]
    assert 'class="show-all" data-remember><summary>Satisfied prerequisites: 1' in folded
    text = _text(waits)
    assert "blocking" in text and "unknown" in text and "satisfied" in text
    assert "rests on: there is no chart gone" in text
    assert "why: Reads its observation contract. · confirmed by decision D1: One." in text
    assert "declared in the chart's Needs column" in text
    assert "read from chart triage, branch" in text
    assert 'href="#initiative-product-observe"' in waits, "the other card, by its anchor"
    assert "no initiative" in _text(waits), "the chart that is not there belongs to none"


def test_suggestions_waiting_overview_and_related_stand_under_their_own_names() -> None:
    got = _cards()
    page = got.page()
    triage = _text(_card(page, "initiative-product-triage"))
    assert "Suggested Suggestions: they never block, and nothing waits on them." in triage
    assert "may need" in triage and "a suggestion: no decision confirms it" in triage
    assert "Overview" in triage and "is part of" in triage
    assert "Related" in triage and "is related to product#1730" in triage
    observe = _card(page, "initiative-product-observe")
    said = _text(observe.split("<h5>Waiting on this</h5>", 1)[1])
    assert said.startswith(
        "1 unfinished workstream of another initiative waits on its work, 1 directly, of Demo epic"
    )
    assert f'href="#{got.dep("triage#L2").id}">its evidence</a>' in observe
    assert "Satisfied prerequisites: 1" in _text(observe), "its own S2 needs its delivered S1"


def test_a_card_with_no_link_says_nothing_waits_and_it_waits_on_nothing_recorded() -> None:
    card = _text(_card(_cards().page(), "initiative-product-ops"))
    assert "Nothing waits on it, and it waits on nothing that is recorded." in card


def test_a_card_whose_links_come_from_its_index_says_links_may_be_missing() -> None:
    card = _text(_card(scope(None, INDEX_ISSUES, epics=EPICS).page(), "initiative-product-triage"))
    assert "Its links are read from the published index on product#10, as its chart was not " \
        "read: links from charts that are not published may be missing." in card  # fmt: skip
    assert "a prerequisite in the published index on product#10, which gives no reason" in card
    unread = _text(_card(scope(None, {10: "open"}, features=({"epic": "product#10"},)).page(),
                         "initiative-product-10"))  # fmt: skip
    assert f"Its links were not read: the charts of {REPO} were not read" in unread
    assert "waits on nothing that is recorded" not in unread


def test_a_card_whose_chart_cannot_be_read_never_says_it_waits_on_nothing() -> None:
    """Found in the browser walk: a chart that cannot be read, which another chart's row names,
    said it waited on nothing recorded beside the link that waits on it: unread read as none."""
    got = scope(fleet(observe="no front matter\n"), OPEN)
    card = _text(_card(got.page(), "initiative-product-observe"))
    assert "Its links were not read: chart observe cannot be read" in card
    assert "waits on nothing that is recorded" not in card
    assert "Waits on Not known: its links were not read." in card
    assert "Waiting on this" in card, "what waits on it was read, from the other chart"


def test_the_dependency_filter_values_are_on_the_card_and_its_lifecycle_row() -> None:
    page = _cards().page()
    card = re.search(r'<article class="init" id="initiative-product-triage" ([^>]*)>', page)
    row = re.search(r'<div class="lc-row" id="lc-initiative-product-triage" ([^>]*)>', page)
    assert card and row and card[1] == row[1]
    assert 'data-f-dependency="waiting unknown-prerequisite suggested"' in card[1]
    observe = re.search(r'<article class="init" id="initiative-product-observe" ([^>]*)>', page)
    assert observe and 'data-f-dependency="waited-on suggested"' in observe[1]
    assert '<li data-dim="dependency" data-name="Dependency">' in page


def test_each_link_row_has_an_id_unique_on_the_page_also_when_a_chart_repeats_one() -> None:
    twice = "| L2 | needs | S1 | epic:observe#S1 | Again, under the same id. | D2 |\n"
    texts = fleet(triage=chart(TRIAGE + twice, s1="#11", s2="#12"))
    got = scope(texts, OPEN, features=({"title": "Shares", "ids": ["product#12"]},))
    page = got.page()
    ids = _ids(page)
    assert [i for i, n in Counter(ids).items() if n > 1] == []
    rows = {d.id for d in got.links.deps if d.link == "triage#L2"}
    assert len(rows) == 2
    shared = [(i, d) for i, d in got.links.cards["initiative-shares"].waits_on]
    shared = [(i, d) for i, d in shared if d.link == "triage#L2"]
    assert len(shared) == 1, "a group holding the dependent lists what it waits on"
    assert shared[0][0] not in rows and f'<li id="{shared[0][0]}">' in page, "with its own id"


HOSTILE = "<script>alert(1)</script>"


def test_hostile_reasons_decisions_and_titles_stay_text_and_two_renders_are_equal() -> None:
    rows = TRIAGE.replace("Reads its observation contract.", HOSTILE)
    text = chart(rows, s1="#11", s2="#12").replace("| D1 | One. |", f"| D1 | {HOSTILE} |")
    got = scope(fleet(triage=text.replace("# Demo epic", f"# {HOSTILE}")), OPEN)
    page = got.page()
    assert "<script>alert" not in _main(page)
    assert "why: &lt;script&gt;alert(1)&lt;/script&gt;" in _main(page)
    assert "decision D1: &lt;script&gt;" in _main(page)
    assert page == got.page()
    again = scope(fleet(triage=text.replace("# Demo epic", f"# {HOSTILE}")), OPEN)
    assert again.page() == page


def _closed_observe() -> tuple[Scope, str]:
    """triage (open) waits on observe (completed: its chart closed, its issues closed)."""
    got = scope(fleet(), {11: "open", 12: "open", 21: "closed", 22: "closed"},
                closed=frozenset({"observe"}))  # fmt: skip
    assert next(i for i in got.found if i.anchor == "initiative-product-observe").progress == (
        "completed"
    )
    return got, got.page()


@needs_node
def test_an_address_naming_a_folded_row_opens_what_folds_it() -> None:
    got, page = _closed_observe()
    row = got.dep("triage#L2").id
    _run(
        f"""
const p = with_(load({json.dumps("#" + row)}));
const row = p.body.querySelector({json.dumps("li#" + row)});
assert.ok(row, "the row is on the page");
for (let n = row; n; n = n.parentElement) {{
  if (n.tagName === "DETAILS") {{ assert.ok(n.open, "what folds it opens: " + n.id); }}
}}
""",
        page,
    )


@needs_node
def test_a_link_to_another_card_switches_the_view_and_opens_what_hides_it() -> None:
    _, page = _closed_observe()
    _run(
        """
const p = with_(load("#lifecycle"));
assert.ok(!p.panel("lifecycle").hidden, "Lifecycle is shown");
const card = p.card("initiative-product-triage");
const link = card.querySelector('a[href="#initiative-product-observe"]');
assert.ok(link, "the triage card links to observe's card");
p.go(link.getAttribute("href"));
p.settle();
assert.ok(!p.panel("priority").hidden, "the card's view is shown");
assert.ok(p.body.querySelector("details#completed").open, "its closed section opens");
""",
        page,
    )


# ------------------------------------------------------------ the phase 2 review (p2-r1 to r12)


def _rows(*rows: str) -> str:
    return "".join(f"| L{n} | {row} |\n" for n, row in enumerate(rows, 1))


def _one(rows: str = "", *, s1: str = "", s2: str = "", issue: str | None = None) -> str:
    """A chart of two children that need nothing of each other."""
    return chart(rows, s1=s1, s2=s2, issue=issue, needs=False)


def _keys(reached: object) -> set[str]:
    return {r.end.key for r in reached}  # type: ignore[attr-defined]


def test_p2_r1_a_target_in_a_chart_that_cannot_be_read_counts_on_its_card() -> None:
    texts = {"a": _one(_rows("needs | S1 | epic:broken#S1 | x | D1"), s1="#1"),
             "broken": "no front matter\n"}  # fmt: skip
    got = scope(texts, {1: "open"})
    impact = got.card("broken").impact
    assert impact.waiting == () and _keys(impact.unknown) == {f"{REPO}#1"}
    said = _text(_card(got.page(), "initiative-product-broken"))
    assert "No unfinished workstream of another initiative waits on its work; 1 more may, " \
        "through a link of unknown state" in said  # fmt: skip


def test_p2_r1_a_target_in_an_unread_chart_resolves_through_its_own_index() -> None:
    index = _index("broken", [("S1", 31, []), ("S2", 32, [])], [])
    texts = {"a": _one(_rows("needs | S1 | epic:broken#S2 | x | D1"), s1="#1"),
             "broken": "no front matter\n"}  # fmt: skip
    got = scope(texts, {1: "open", 30: "open", 31: "open", 32: "open"},
                epics={f"{REPO}#30": index})  # fmt: skip
    dep = got.dep("a#L1")
    assert dep.prerequisite.key == f"{REPO}#32" and dep.state == "unknown"
    assert _keys(got.card("broken").impact.unknown) == {f"{REPO}#1"}


def test_p2_r1_an_index_target_the_row_gives_no_issue_for_resolves_through_its_own_index() -> None:
    triage = _index("triage", [("S2", 12, [])],
                    [_link("L2", "needs", "S2", True, "#20", "S2")])  # fmt: skip
    observe = _index("observe", [("S2", 22, [])], [])
    got = scope(None, {10: "open", 12: "open", 20: "open", 22: "open"},
                epics={f"{REPO}#10": triage, f"{REPO}#20": observe})  # fmt: skip
    dep = got.dep("product#10 L2")
    assert dep.prerequisite.key == f"{REPO}#22"
    assert (dep.state, dep.cause) == ("blocking", "it is not delivered")
    assert _keys(got.card("observe").impact.waiting) == {f"{REPO}#12"}


def test_p2_r2_a_claim_that_nothing_is_linked_names_the_charts_that_were_not_read() -> None:
    got = scope({"x": _one(s1="#1"), "broken": "no front matter\n"}, {1: "open"})
    said = _text(_card(got.page(), "initiative-product-x"))
    assert "Nothing waits on it, and it waits on nothing that is recorded in the charts that " \
        f"were read; not read: chart broken of {REPO} (" in said  # fmt: skip
    card = got.card("x")
    assert len(card.elsewhere) == 1 and card.elsewhere[0].startswith(f"chart broken of {REPO} (")
    group = scope(None, {1: "open"}, features=({"title": "Group", "ids": ["product#1"]},))
    said = _text(_card(group.page(), "initiative-group"))
    assert f"in the charts that were read; not read: the charts of {REPO} ({NO_CLONE})" in said
    assert got.card("broken").elsewhere == (), "its own chart is said apart"


def test_p2_r3_links_of_finished_work_stand_apart_and_set_no_filter_value() -> None:
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1", s2="#2"),
             "b": _one(s1="#3")}  # fmt: skip
    got = scope(texts, {1: "closed", 2: "open", 3: "open"})
    card = got.card("a")
    assert card.waits_on == () and [d.link for _, d in card.finished] == ["a#L1"]
    assert card.values() == [] and got.card("b").waiting == ()
    page = got.page()
    deps = _card(page, "initiative-product-a").split('<div class="deps">', 1)[1]
    assert "link-blocking" not in deps
    assert "Of finished work" in _text(deps) and "its work is finished" in _text(deps)
    assert "rests on: it is not delivered" in _text(deps), "its evidence is kept"


def test_p2_r4_the_impact_counts_other_initiatives_and_its_own_apart() -> None:
    got = scope({"a": chart(s1="#1", s2="#2")}, {1: "open", 2: "open"})
    said = _text(_card(got.page(), "initiative-product-a"))
    assert "No unfinished workstream of another initiative waits on its work. 1 of its own " \
        "workstreams waits on others of its own." in said  # fmt: skip
    assert got.card("a").impact.own == 1 and got.card("a").impact.waiting == ()
    assert dict(FILTER)["waited-on"] == "has other initiatives waiting"


def test_p2_r5_a_row_with_no_decision_is_a_suggestion_whatever_its_state() -> None:
    got = scope({"a": _one(_rows("needs | S1 | nonsense | Maybe. | "), s1="#1")}, {1: "open"})
    dep = got.dep("a#L1")
    assert (dep.group, dep.state) == ("suggested", "unknown")
    assert got.card("a").waits_on == () and got.card("a").values() == ["suggested"]
    read = got.charts[REPO].charts
    assert read is not None
    assert held(read, "a", "S1", FactStates(EpicRelationships(got.facts, got.charts), REPO)) == []
    row = re.search(rf'<li id="{dep.id}">.*?</li>', got.page(), re.S)
    assert row and 'class="pill link-proposed">suggested' in row[0]
    assert "rests on: its To names no chart, child or issue" in _text(row[0])


def test_p2_r6_a_row_from_no_child_holds_the_chart_s_own_sub_features() -> None:
    texts = {"a": _one(_rows("needs | S9 | epic:b#S1 | x | D1"), s1="#1", s2="#2"),
             "b": _one(s1="#3")}  # fmt: skip
    got = scope(texts, {1: "open", 2: "open", 3: "open"})
    assert _keys(got.card("b").impact.waiting) == {f"{REPO}#1", f"{REPO}#2"}
    assert got.dep("a#L1").dependent.keys == (f"{REPO}#1", f"{REPO}#2")
    epic = _issue(10).model_copy(update={"native": NativeParent(
        state="open", complete=True,
        children={f"{REPO}#1": "open", f"{REPO}#2": "open", f"{REPO}#99": "open"})})  # fmt: skip
    texts = {"a": _one(_rows("needs |  | epic:b#S1 | x | D1"), s1="#1", s2="#2", issue="#10"),
             "b": _one(s1="#3")}  # fmt: skip
    got = scope(texts, [epic, *(_issue(n) for n in (1, 2, 3, 99))])
    assert got.dep("a#L1").dependent.keys == (f"{REPO}#1", f"{REPO}#2")
    assert f"{REPO}#99" not in _keys(got.card("b").impact.waiting), "a child the chart lacks"


def test_p2_r7_a_satisfied_prerequisite_says_what_its_nested_card_or_unread_labels_owe() -> None:
    gated = _issue(21, "closed", prs=(_gated(121, ["gate:tester"]),))
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"),
             "b": _one(s1="#20"), "c": _one(s1="#21", issue="#20")}  # fmt: skip
    got = scope(texts, [_issue(1), _issue(20, "closed"), gated])
    dep = got.dep("a#L1")
    assert dep.state == "satisfied"
    assert any("still owes verification" in o and "gate:tester is still owed (#121)" in o
               for o in dep.owes), dep.owes  # fmt: skip
    deeper = {**texts, "c": _one(s1="#30", issue="#20"), "d": _one(s1="#21", issue="#30")}
    got = scope(deeper, [_issue(1), _issue(20, "closed"), _issue(30, "closed"), gated])
    assert any("gate:tester is still owed (#121)" in o for o in got.dep("a#L1").owes), (
        "a card nested in a nested card"
    )
    unread = PullRequest(
        repo=OTHER, number=7, title="PR", state="MERGED", is_draft=False,
        url=f"https://github.com/{OTHER}/pull/7", labels=None,
    )  # fmt: skip
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"), "b": _one(s1="#22")}
    got = scope(texts, [_issue(1), _issue(22, "closed", prs=(unread,))])
    assert any("whether a post-merge check was asked for is not recorded" in o
               for o in got.dep("a#L1").owes), got.dep("a#L1").owes  # fmt: skip


def test_p2_r8_an_index_is_not_read_when_a_chart_of_its_epic_was_and_ambiguity_says_so() -> None:
    index = _index("a", [("S1", 1, [])], [_link("L1", "needs", "S1", True, "#7", "S1", "#8")])
    texts = {"a": _one(s1="#1", issue="#5"), "b": _one(s1="#2", issue="#5")}
    got = scope(texts, {1: "open", 2: "open", 5: "open", 7: "open", 8: "open"},
                epics={f"{REPO}#5": index})  # fmt: skip
    card = got.links.cards["initiative-product-5"]
    assert card.index is None and card.ambiguous
    assert not [d for d in got.links.deps if d.declared in ("index", "index-needs")]
    said = _text(_card(got.page(), "initiative-product-5"))
    assert "Which chart is its own is ambiguous" in said and "chart was not read" not in said


def test_p2_r9_no_control_id_equals_an_anchor_or_another_id() -> None:
    texts = {"gate": _one(s1="#1"), "gate-waiting": _one(s1="#3"),
             "x": _one(_rows("needs | S1 | epic:gate#S1 | x | D1"), s1="#2")}  # fmt: skip
    page = scope(texts, {1: "open", 2: "open", 3: "open"}).page()
    assert [i for i, n in Counter(_ids(page)).items() if n > 1] == []
    assert page.count('id="initiative-product-gate-waiting"') == 1
    assert 'id="initiative-product-gate-waiting-2" class="show-all"' in page
    assert 'id="initiative-product-x-ws" class="ws show-all"' in page, "a free id is kept"


def test_p2_r10_a_related_issue_that_is_an_epic_links_to_its_card_and_shows_there() -> None:
    texts = {"a": _one(_rows("related |  | #20 | Also. | "), s1="#1"),
             "b": _one(s1="#21", issue="#20")}  # fmt: skip
    got = scope(texts, {1: "open", 20: "open", 21: "open"})
    dep = got.dep("a#L1")
    assert dep.prerequisite.owner == "initiative-product-b"
    assert dep in got.card("b").related
    row = _card(got.page(), "initiative-product-a").split("<h5>Related</h5>", 1)[1]
    assert 'href="#initiative-product-b"' in row
    nested = {**texts, "n": _one(s1="#20")}  # chart n lists the epic #20 as its child
    got = scope(nested, {1: "open", 20: "open", 21: "open"})
    assert got.dep("a#L1").prerequisite.owner == "initiative-product-b", "the epic it is"


def test_p2_r11_the_impact_names_every_initiative_a_shared_workstream_is_on() -> None:
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"),
             "b": _one(s1="#2"), "c": _one(s1="#1")}  # fmt: skip
    got = scope(texts, {1: "open", 2: "open"})
    impact = got.card("b").impact
    assert _keys(impact.waiting) == {f"{REPO}#1"}, "counted once"
    assert impact.initiatives == ("initiative-product-a", "initiative-product-c")


def test_p2_r12_only_a_known_waiter_sets_has_others_waiting() -> None:
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"), "b": _one(s1="#3")}
    card = scope(texts, {1: "open"}).card("b")
    assert card.impact.waiting == () and _keys(card.impact.unknown) == {f"{REPO}#1"}
    assert "waited-on" not in card.values()


def test_p2_r12_a_whole_chart_with_no_child_is_held_by_its_own_card() -> None:
    empty = EPIC.replace("| S1 | first | | | The first. |\n", "").replace(
        "| S2 | second | | S1 | The second. |\n", ""
    )
    texts = {"a": _one(_rows("needs | S1 | epic:e | x | D1"), s1="#1"), "e": empty}
    got = scope(texts, {1: "open"})
    assert _keys(got.card("e").impact.unknown) == {f"{REPO}#1"}
    assert got.dep("a#L1").prerequisite.keys == (f"{REPO}:e",)


def test_p2_r12_targets_the_page_cannot_place_keep_their_own_ends() -> None:
    texts = {"a": _one(_rows("needs | S1 | nonsense | x | D1", "needs | S1 | other words | y | D1"),
                       s1="#1")}  # fmt: skip
    got = scope(texts, {1: "open"})
    one, two = got.dep("a#L1").prerequisite, got.dep("a#L2").prerequisite
    assert (one.label, two.label) == ("nonsense", "other words") and one.key != two.key
    rows = [_link(f"L{n}", "needs", "S1", True, f"#{n + 39}", "S1") for n in (1, 2)]
    index = _index("t", [("S1", 11, [])], rows)
    got = scope(None, {10: "open", 11: "open", 40: "open", 41: "open"},
                epics={f"{REPO}#10": index})  # fmt: skip
    one, two = got.dep("product#10 L1").prerequisite, got.dep("product#10 L2").prerequisite
    assert (one.label, two.label) == ("S1 of product#40", "S1 of product#41")
    assert one.key != two.key


def test_p2_r12_an_end_shows_its_parking_and_its_label_as_text() -> None:
    raw = "| L5 | needs | S1 | <b>x</b> | Raw. | D9 |\n"
    texts = fleet(triage=chart(TRIAGE + raw, s1="#11", s2="#12"))
    got = scope(texts, OPEN, parked=(22,))
    page = got.page()
    l2 = re.search(rf'<li id="{got.dep("triage#L2").id}">.*?</li>', page, re.S)
    assert l2 and '<span class="tag">parked</span>' in l2[0]
    l5 = re.search(rf'<li id="{got.dep("triage#L5").id}">.*?</li>', page, re.S)
    assert l5 and "&lt;b&gt;x&lt;/b&gt;" in l5[0] and "<b>x</b>" not in l5[0]
    assert "confirmed by decision D9, which the chart lacks" in _text(l5[0])


# ------------------------------------------------------------ the first fix check (p2-r2 to r16)

BROKEN = f"chart broken of {REPO} (line 1: an epic starts with a `---` front matter block)"
OWN_BRANCH = f"the charts of {REPO} ({NO_CLONE})"
OTHER_BRANCH = f"the charts of {OTHER} ({NO_CLONE})"
NOTHING = "Nothing waits on it, and it waits on nothing that is recorded"
INDEXED = (
    "Its links are read from the published index on product#10, as its chart was not read: "
    "links from charts that are not published may be missing. "
)
UNREAD_MINE = (
    "Its links were not read: chart mine cannot be read: line 1: an epic starts with a `---` "
    "front matter block."
)
AMBIGUOUS = (
    "Which chart is its own is ambiguous, so its links are not known here: team/product#10 is "
    "named by more than one chart: mine, twin."
)


def _limited(*unread: str) -> str:
    return f"{NOTHING} in the charts that were read; not read: {'; '.join(unread)}."


CLAIMS = {
    # (own chart, the other charts, its index): what a card with no link says
    ("read", "all read", "none"): f"{NOTHING}.",
    ("read", "all read", "index"): f"{NOTHING}.",
    ("read", "one unread", "none"): _limited(BROKEN),
    ("read", "one unread", "index"): _limited(BROKEN),
    ("read", "other branch", "none"): _limited(OTHER_BRANCH),
    ("read", "other branch", "index"): _limited(OTHER_BRANCH),
    ("unread", "all read", "none"): UNREAD_MINE,
    ("unread", "all read", "index"): INDEXED + f"{NOTHING}.",
    ("unread", "one unread", "none"): UNREAD_MINE,
    ("unread", "one unread", "index"): INDEXED + _limited(BROKEN),
    ("unread", "other branch", "none"): UNREAD_MINE,
    ("unread", "other branch", "index"): INDEXED + _limited(OTHER_BRANCH),
    ("none", "all read", "none"): f"{NOTHING}.",
    ("none", "all read", "index"): INDEXED + f"{NOTHING}.",
    ("none", "one unread", "none"): _limited(BROKEN),
    ("none", "one unread", "index"): INDEXED + _limited(BROKEN),
    ("none", "own branch", "none"): f"Its links were not read: the charts of {REPO} were not "
    f"read: {NO_CLONE}.",
    ("none", "own branch", "index"): INDEXED + _limited(OWN_BRANCH),
    ("none", "other branch", "none"): _limited(OTHER_BRANCH),
    ("none", "other branch", "index"): INDEXED + _limited(OTHER_BRANCH),
    ("ambiguous", "all read", "none"): AMBIGUOUS,
    ("ambiguous", "all read", "index"): AMBIGUOUS,
    ("ambiguous", "one unread", "none"): AMBIGUOUS,
    ("ambiguous", "one unread", "index"): AMBIGUOUS,
    ("ambiguous", "other branch", "none"): AMBIGUOUS,
    ("ambiguous", "other branch", "index"): AMBIGUOUS,
}
"""A chart's own branch cannot be unread while the chart is read, unreadable or ambiguous."""


LOST = "`nowhere` names no repo of the scope"
ENTRIES = ("named", "unidentified", "partly")
"""Its ranked entry: an epic fr identifies, one whose repo it cannot, a group of two ids of
which it identifies one."""


def _claimed(own: str, others: str, index: str, entry: str) -> str:
    """What the card of *entry* says with no link, over the charts of *own* and *others*."""
    if entry == "named":
        return CLAIMS[own, others, index]
    if entry == "unidentified":
        return f"Its links are not known: {LOST}."
    unread = [f"chart mine of {REPO} (line 1: an epic starts with a `---` front matter block)"
              ] if own == "unread" else []  # fmt: skip
    unread += {"one unread": [BROKEN], "own branch": [OWN_BRANCH], "other branch": [OTHER_BRANCH]
               }.get(others, [])  # fmt: skip
    limits = [f"not read: {'; '.join(sorted(unread))}"] if unread else []
    limits.append(f"not identified: nowhere#3 ({LOST})")
    return f"{NOTHING} in the charts that were read; {'; '.join(limits)}."


@pytest.mark.parametrize(
    ("own", "others", "index", "entry"),
    [(*c, e) for c in CLAIMS for e in ENTRIES],
    ids="-".join,
)
def test_p2_r2_r15_r19_a_claim_of_none_says_what_was_not_read(
    own: str, others: str, index: str, entry: str
) -> None:
    texts: dict[str, str] | None = {"x": _one(s1="#21")}
    if own in ("read", "ambiguous"):
        texts["mine"] = _one(s1="#11", issue="#10")  # type: ignore[index]
    if own == "unread":
        texts["mine"] = "no front matter\n"  # type: ignore[index]
    if own == "ambiguous":
        texts["twin"] = _one(s1="#12", issue="#10")  # type: ignore[index]
    if others == "one unread":
        texts["broken"] = "no front matter\n"  # type: ignore[index]
    if others == "own branch":
        texts = None
    slug = "ten" if own == "none" else "mine"
    epics = {f"{REPO}#10": _index(slug, [("S1", 11, [])], [])} if index == "index" else None
    repos = (REPO, OTHER) if others == "other branch" else (REPO,)
    entries = {"named": {"epic": "product#10"}, "unidentified": {"epic": "nowhere#10"},
               "partly": {"title": "Part", "ids": ["product#11", "nowhere#3"]}}  # fmt: skip
    got = scope(texts, {10: "open", 11: "open", 12: "open", 21: "open"}, epics=epics,
                repos=repos, features=(entries[entry],))  # fmt: skip
    anchor = {"read": "initiative-product-mine", "unread": "initiative-product-mine",
              "ambiguous": "initiative-product-10"}.get(own)  # fmt: skip
    anchor = anchor or ("initiative-product-ten" if index == "index" else "initiative-product-10")
    anchor = {"unidentified": "initiative-entry", "partly": "initiative-part"}.get(entry, anchor)
    deps = re.search(r'<div class="deps">.*?</div>', _card(got.page(), anchor), re.S)
    assert deps and _text(deps[0]) == _claimed(own, others, index, entry)


def test_p2_r2_a_card_of_an_unread_branch_limits_its_claim_of_none() -> None:
    index = _index("ten", [("S1", 11, [])], [_link("L1", "related", None, False, issue="#20")])
    got = scope(None, {10: "open", 11: "open", 20: "open"}, epics={f"{REPO}#10": index},
                features=({"epic": "product#20"},))  # fmt: skip
    said = _text(_card(got.page(), "initiative-product-20"))
    assert "Not known: its links were not read." in said
    assert "No unfinished workstream of another initiative waits on its work in the charts " \
        f"that were read; not read: {OWN_BRANCH}." in said  # fmt: skip


def test_p2_r3_finished_is_asked_of_the_work_each_card_holds() -> None:
    texts = {"alpha": _one(_rows("needs |  | epic:b#S1 | x | D1"), s1="#1", s2="#20"),
             "b": _one(s1="#3")}  # fmt: skip
    got = scope(texts, {1: "closed", 3: "open", 20: "open"},
                features=({"title": "Done", "ids": ["product#1"]},))  # fmt: skip
    done, alpha = got.links.cards["initiative-done"], got.card("alpha")
    assert [d.link for _, d in done.finished] == ["alpha#L1"] and done.waits_on == ()
    assert done.values() == [], "its work at the link is finished"
    assert [d.link for _, d in alpha.waits_on] == ["alpha#L1"] and alpha.finished == ()
    assert "unknown-prerequisite" in alpha.values(), "#20 of the same row is not finished"


def test_p2_r12_two_undisclosed_index_links_keep_their_own_ends() -> None:
    hidden = [_link("L1", "needs", "S1", True), _link("L2", "needs", "S2", True)]
    index = _index("t", [("S1", 11, []), ("S2", 12, [])], hidden)
    got = scope(None, {10: "open", 11: "open", 12: "open"}, epics={f"{REPO}#10": index})
    one, two = got.dep("product#10 L1").prerequisite, got.dep("product#10 L2").prerequisite
    assert one.key != two.key and one.cards == two.cards == ()


def test_p2_r12_a_nested_epic_s_card_is_among_the_cards_of_its_end() -> None:
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"),
             "b": _one(s1="#20"), "c": _one(s1="#21", issue="#20")}  # fmt: skip
    got = scope(texts, {1: "open", 20: "open", 21: "open"})
    assert "initiative-product-c" in got.dep("a#L1").prerequisite.cards
    assert f"{REPO}#1" in _keys(got.card("c").impact.waiting)


def test_p2_r13_its_own_waiting_leaves_finished_work_out_and_unknown_apart() -> None:
    got = scope({"a": chart(s1="#1", s2="#2")}, {1: "open", 2: "closed"})
    assert "of its own" not in _text(_card(got.page(), "initiative-product-a")), "S2 is finished"
    impact = got.card("a").impact
    assert (impact.own, impact.own_unknown) == (0, 0)
    got = scope({"a": chart(s1="#1", s2="#2")}, {2: "open"})
    impact = got.card("a").impact
    assert (impact.own, impact.own_unknown) == (0, 1), "#1 is not collected: its link is unknown"
    said = _text(_card(got.page(), "initiative-product-a"))
    assert "1 of its own workstreams may wait on others of its own, through a link of unknown " \
        "state." in said  # fmt: skip


def test_p2_r14_overview_and_related_rows_stand_on_the_chart_that_declares_them() -> None:
    got = scope(fleet(), OPEN, features=({"title": "Shares", "ids": ["product#12"]},))
    shares = got.links.cards["initiative-shares"]
    assert shares.overview == () and shares.related == ()
    assert [d.link for d in got.card("triage").overview] == ["triage#L1"]
    assert got.card("ops").overview == (), "the overview it names is no overview of its own"


def test_p2_r15_an_ambiguous_card_never_says_it_waits_on_nothing() -> None:
    texts = {"a": _one(_rows("needs | S1 | epic:c#S1 | x | D1"), issue="#5"),
             "b": _one(s1="#2", issue="#5"), "c": _one(s1="#3")}  # fmt: skip
    got = scope(texts, {2: "open", 3: "open", 5: "open"}, features=({"epic": "product#5"},))
    said = _text(_card(got.page(), "initiative-product-5"))
    assert "waits on nothing" not in said and "Which chart is its own is ambiguous" in said
    texts["c"] = _one(_rows("related |  | #5 | Also. | "), s1="#3")
    got = scope(texts, {2: "open", 3: "open", 5: "open"}, features=({"epic": "product#5"},))
    said = _text(_card(got.page(), "initiative-product-5"))
    assert "Related" in said, "a card with a link, whose own waits are not known"
    assert "Not known here: which chart is its own is ambiguous." in said
    assert "waits on nothing" not in said
    assert "No unfinished workstream of another initiative waits on its work in the charts that " \
        "were read; which chart is its own is ambiguous." in said  # fmt: skip


def test_p2_r16_an_end_belongs_to_the_chart_that_names_it() -> None:
    texts = {"alpha": _one(s1="#1"), "charlie": _one(s1="#1"),
             "delta": _one(_rows("needs | S1 | epic:charlie#S1 | x | D1"), s1="#4")}  # fmt: skip
    got = scope(texts, {1: "open", 4: "open"})
    end = got.dep("delta#L1").prerequisite
    assert end.owner == "initiative-product-charlie"
    assert {"initiative-product-alpha", "initiative-product-charlie"} <= set(end.cards)
    page = got.page()
    row = re.search(rf'<li id="{got.dep("delta#L1").id}">.*?</li>', page, re.S)
    assert row and 'href="#initiative-product-charlie"' in row[0]
    assert 'href="#initiative-product-alpha"' not in row[0]
    charlie = _card(page, "initiative-product-charlie").split("<h5>Waiting on this</h5>", 1)[1]
    assert "initiative-product-alpha" not in charlie and "charlie#S1" in _text(charlie)


class _Counted(tuple):  # type: ignore[type-arg]
    """A table of sub-features that counts how often it is read through."""

    reads = 0

    def __iter__(self):  # type: ignore[no-untyped-def]
        _Counted.reads += 1
        return super().__iter__()


@pytest.mark.parametrize("n", [400, 800])
def test_a_large_chart_is_read_through_a_bounded_number_of_times(
    n: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A chart of *n* children, each needing the one before: Roadmap reads its table through a
    fixed number of times, whatever *n*. `Chart.child` scans the table, so each time Roadmap asks
    it counts as a read; `fr.epic.links` asking it for the state of each link does not count,
    as that is how `fr epic links` reads a chart."""
    rows = "".join(f"| S{k} | p{k} | #{k} | {f'S{k - 1}' if k > 1 else ''} | x |\n"
                   for k in range(1, n + 1))  # fmt: skip
    start, end = EPIC.index("| S1 | first |"), EPIC.index("\n## Open questions")
    got = scope({"big": EPIC[:start] + rows + EPIC[end:]}, {k: "open" for k in range(1, n + 1)})
    chart_ = got.charts[REPO].charts.charts["big"]  # type: ignore[union-attr]
    by_id = {sub.id: sub for sub in reversed(chart_.epic.sub_features)}  # the first of an id
    epic = replace(chart_.epic, sub_features=_Counted(chart_.epic.sub_features))
    object.__setattr__(chart_, "epic", epic)

    def child(self: Chart, sid: str | None) -> SubFeature | None:
        if sys._getframe(1).f_globals["__name__"] != "fr.epic.links":
            _Counted.reads += 1  # a scan of the table, asked by Roadmap
        return by_id.get(sid or "") if self is chart_ else None

    monkeypatch.setattr(Chart, "child", child)
    _Counted.reads = 0
    links = dependencies(got.found, got.facts, got.charts, got.lifecycles)
    assert len(links.deps) == n - 1
    assert _Counted.reads <= 8, _Counted.reads


def test_a_repeated_child_is_its_first_as_the_chart_answers() -> None:
    """A chart that repeats an id (the validator refuses it, the reader does not): the end is the
    first of them, the child `Chart.child` judges its state by."""
    text = chart(s1="#1", s2="#2", needs=False).replace("| S2 | second |", "| S1 | second |")
    texts = {"a": text, "b": _one(_rows("needs | S1 | epic:a#S1 | x | D1"), s1="#5")}
    got = scope(texts, {1: "closed", 2: "open", 5: "open"})
    dep = got.dep("b#L1")
    assert dep.prerequisite.keys == (f"{REPO}#1",) and dep.state == "satisfied"


# ------------------------------------------------------------ the second fix check (p2-r17)

SIDES = [
    (hf, hu, elsewhere, hp, kind)
    for hf in (False, True)
    for hu in (False, True)
    for elsewhere in (False, True)
    for hp in (False, True)
    for kind in ("confirmed", "suggested")
]
"""Whether the card holds finished dependents, holds unfinished ones, whether unfinished ones are
another card's, whether it holds the prerequisite; and whether the link is confirmed."""


@pytest.mark.parametrize(
    ("hf", "hu", "elsewhere", "hp", "kind"),
    SIDES,
    ids=[
        "-".join(n for n, on in zip(("hf", "hu", "else", "hp"), c[:4], strict=True) if on) or "none"
        for c in SIDES
    ],
)
def test_p2_r17_a_card_shows_a_link_once_for_each_side_it_is_on(
    hf: bool, hu: bool, elsewhere: bool, hp: bool, kind: str
) -> None:
    subs = ["| S1 | done | #1 | | x |"]  # the chart's finished work, always there
    subs += ["| S2 | mine | #20 | | x |"] if hu else []
    subs += ["| S3 | other | #21 | | x |"] if elsewhere else []
    row = (
        "needs | S9 | epic:beta#S1 | x | D1"
        if kind == "confirmed"
        else "needs |  | epic:beta#S1 | x | "
    )
    text = _one(_rows(row))  # a whole-chart row: its From is none of its children
    start, end = text.index("| S1 | first |"), text.index("\n## Open questions")
    alpha = text[:start] + "\n".join(subs) + "\n" + text[end:]
    ids = ["product#9", *(["product#1"] if hf else []), *(["product#20"] if hu else []),
           *(["product#3"] if hp else [])]  # fmt: skip
    got = scope({"alpha": alpha, "beta": _one(s1="#3")},
                {1: "closed", 3: "open", 9: "open", 20: "open", 21: "open"},
                features=({"title": "Group", "ids": ids},))  # fmt: skip
    card = got.links.cards["initiative-group"]
    on_dependent, on_prerequisite = hf or hu, hp and elsewhere and not hu
    assert [d.link for _, d in card.finished] == (["alpha#L1"] if on_dependent and not hu else [])
    listed = [d.link for _, d in card.waits_on] if kind == "confirmed" else [
        d.link for i, d in card.suggested if i
    ]  # fmt: skip
    assert listed == (["alpha#L1"] if hu else [])
    across = [d.link for d in card.waiting] if kind == "confirmed" else [
        d.link for i, d in card.suggested if not i
    ]  # fmt: skip
    assert across == (["alpha#L1"] if on_prerequisite else [])
    values = set(card.values())
    if kind == "confirmed":
        assert ("waiting" in values) == hu
        assert ("waited-on" in values) == (hp and elsewhere)
    else:
        assert ("suggested" in values) == (hu or on_prerequisite)
    said = _text(_card(got.page(), "initiative-group"))
    if card.finished:
        assert "Its work at these links is finished: they hold none of its work." in said


@pytest.mark.parametrize(
    "row", ["needs | S9 | epic:beta#S1 | x | D1", "needs |  | epic:beta#S1 | x | "]
)
def test_p2_r17_a_finished_row_still_shows_the_work_of_another_card_waiting(row: str) -> None:
    texts = {"alpha": _one(_rows(row), s1="#1", s2="#20"), "beta": _one(s1="#3")}
    got = scope(texts, {1: "closed", 3: "open", 20: "open"},
                features=({"title": "Group", "ids": ["product#1", "product#3"]},))  # fmt: skip
    card = got.links.cards["initiative-group"]
    assert [d.link for _, d in card.finished] == ["alpha#L1"]
    page = got.page()
    if "D1" in row:
        assert [d.link for d in card.waiting] == ["alpha#L1"]
        said = _card(page, "initiative-group").split("<h5>Waiting on this</h5>", 1)[1]
        assert f'<li id="{got.dep("alpha#L1").id}' not in said, "its row lives on alpha's card"
        assert "needs <code>beta#S1</code>" in said, "but the link stands under Waiting on this"
    else:
        assert [d.link for i, d in card.suggested if not i] == ["alpha#L1"]
        assert "suggested" in card.values()


# ------------------------------------------------------------ the whole review (p2-r18 to r22)


def test_p2_r20_a_chart_holds_its_children_whoever_names_them() -> None:
    """Charts a and b both name #10, so neither joins it; a lists #5, which chart c lists too,
    and c's S2 needs it. Card a holds #5 all the same: what waits on #5 waits on a."""
    texts = {"a": _one(s1="#5", issue="#10"), "b": _one(s1="#6", issue="#10"),
             "c": chart(s1="#5")}  # fmt: skip
    got = scope(texts, {5: "open", 6: "open", 10: "open"})
    a = got.card("a")
    assert f"{REPO}#5" in got.links.starts["initiative-product-a"]
    assert f"{REPO}:c#S2" in _keys(a.impact.waiting)
    assert "Nothing waits on it" not in _text(_card(got.page(), "initiative-product-a"))


def _needs_of(epic: str, child: str, n: int) -> EpicIndex:
    """The index of an epic whose one sub-feature, #n, needs *child* of *epic*."""
    return _index(f"i{n}", [("S1", n, [])], [_link("L1", "needs", "S1", True, epic, child)])


def test_p2_r21_two_indexes_with_one_slug_keep_their_sub_features_apart() -> None:
    epics = {
        f"{REPO}#10": _index("same", [("S1", None, [])], []),
        f"{REPO}#20": _index("same", [("S1", None, [])], []),
        f"{REPO}#30": _needs_of("#10", "S1", 31),
        f"{REPO}#40": _needs_of("#20", "S1", 41),
    }
    got = scope(None, {n: "open" for n in (10, 20, 30, 31, 40, 41)}, epics=epics)
    for epic, waits in ((10, 31), (20, 41)):
        card = got.links.cards[f"initiative-product-{epic}"]
        assert [d.link for d in card.waiting] == [f"product#{waits - 1} L1"], epic
        assert _keys(card.impact.unknown) == {f"{REPO}#{waits}"}, epic
        key = got.dep(f"product#{waits - 1} L1").prerequisite.key
        assert key == f"{REPO}#{epic}/S1" and key in got.links.starts[f"initiative-product-{epic}"]
        stream = got.dep(f"product#{waits - 1} L1").prerequisite.stream
        assert stream is not None and stream.key == "S1", "the epic's own sub-feature, one key"


def test_p2_r21_an_index_slug_beside_another_epic_s_chart_is_keyed_by_its_epic() -> None:
    texts = {"same": _one(s1="#5", issue="#11")}
    epics = {f"{REPO}#10": _index("same", [("S1", None, [])], []),
             f"{REPO}#30": _needs_of("#10", "S1", 31)}  # fmt: skip
    got = scope(texts, {5: "open", 10: "open", 11: "open", 30: "open", 31: "open"}, epics=epics,
                features=({"epic": "product#10"},))  # fmt: skip
    end = got.dep("product#30 L1").prerequisite
    assert end.key == f"{REPO}#10/S1" and "initiative-product-same" not in end.cards
    assert end.key in got.links.starts["initiative-product-10"]


def test_p2_r19_an_entry_fr_cannot_identify_knows_nothing_of_its_links() -> None:
    """Two repos are named `product`: an epic, a chart and an id of that name identify
    nothing, though `team/product#1` waits on `b#S1`; a group with one member identified
    shows that one, and says it of what it identified."""
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"), "b": _one(s1="#2")}
    got = scope(texts, {1: "open", 2: "open"}, repos=(REPO, "other/product", OTHER),
                features=({"title": "E", "epic": "product#10"},
                          {"title": "C", "chart": "product:b"},
                          {"title": "G", "ids": ["product#1"]},
                          {"title": "H", "ids": ["product#1", "tools#3"]}))  # fmt: skip
    page, why = got.page(), "`product` names more than one repo: other/product, team/product"
    for anchor in ("initiative-e", "initiative-c", "initiative-g"):
        said = _text(_card(page, anchor))
        assert "Its links are not known: " in said and why in said, anchor
        assert "waits on nothing" not in said and "Nothing waits" not in said, anchor
    said = _text(_card(page, "initiative-h"))
    assert f"not identified: product#1 ({why})." in said
    assert got.links.cards["initiative-h"].unknown == ()


OLD = (
    "its index's relationships were not collected: the facts are at schema 27, and an index's "
    "relationships are collected from schema 28"
)


def test_p2_r22_old_facts_hold_no_index_links_so_nothing_is_claimed_absent() -> None:
    """Facts at schema 27 hold an index's sub-features and their Needs, never its
    relationships: the card read from it says so and claims nothing absent, and a claim of
    another card names what was not collected."""
    texts = {"t": "no front matter\n", "x": _one(s1="#21")}
    epics = {f"{REPO}#10": _index("t", [("S1", 11, []), ("S2", 12, ["S1"])], [])}
    issues = {10: "open", 11: "open", 12: "open", 21: "open"}
    got = scope(texts, issues, epics=epics, schema=27)
    page = got.page()
    said = _text(_card(page, "initiative-product-t"))
    assert f"Its links are not known: {OLD}." in said
    assert [d.link for _, d in got.card("t").waits_on] == ["product#10 S2>S1"], "its Needs stay"
    assert "nothing that is recorded" not in said and "No unfinished workstream" not in said
    other = _text(_card(page, "initiative-product-x"))
    assert (
        "not read: chart t of team/product (line 1: an epic starts with a `---` front matter "
        "block); the relationships of the published index on product#10 (not collected: the "
        "facts are at schema 27, below 28)."
    ) in other
    assert "not collected" not in _text(_card(scope(texts, issues, epics=epics).page(),
                                              "initiative-product-x"))  # fmt: skip


OWING = ("held", "walk", "unrecorded", "passed", "none")
PLACES = ("itself", "child", "grandchild", "index")


def _worked(n: int, state: str, merged: str) -> Issue:
    """Issue *n* in *state* whose merged work is *merged*; its pull request is 100 + n."""
    pr = PullRequest(
        repo=REPO if merged != "unrecorded" else OTHER, number=100 + n, title="PR",
        state="MERGED", is_draft=False, url=f"https://github.com/{REPO}/pull/{100 + n}",
        labels={"held": ["gate:tester"], "passed": ["gate:tester-passed"]}.get(merged),
        passes_counted=["gate:tester-passed"] if merged == "passed" else None,
    )  # fmt: skip
    prs = (pr,) if merged in ("held", "unrecorded", "passed") else ()
    labels = ["fr:awaiting-live"] if merged == "walk" else []
    return _issue(n, state, prs=prs).model_copy(update={"labels": labels})


OWED_CASES = [(p, s, m) for p in PLACES for s in ("closed", "open") for m in OWING]


@pytest.mark.parametrize(("place", "state", "merged"), OWED_CASES, ids=map("-".join, OWED_CASES))
def test_p2_r18_a_satisfied_prerequisite_asks_its_work_what_it_still_owes(
    place: str, state: str, merged: str
) -> None:
    """What a satisfied prerequisite still owes is asked of the work: its own issue and every
    issue nested below it, on a card or not, whatever its stage."""
    n = {"itself": 20, "child": 21, "grandchild": 22, "index": 22}[place]
    texts: dict[str, str] | None = {
        "a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"), "b": _one(s1="#20"),
        **({"c": _one(s1="#21", issue="#20")} if place in ("child", "grandchild") else {}),
        **({"d": _one(s1="#22", issue="#21")} if place == "grandchild" else {}),
    }  # fmt: skip
    epics = None
    if place == "index":  # #20 has no index and no card; the index names its S2, #22
        texts = None
        link = _link("L1", "needs", "S1", True, "#20", "S2", "#22")
        epics = {f"{REPO}#30": _index("i30", [("S1", 31, [])], [link])}
    plain = [_issue(k, "closed") for k in (20, 21) if k != n]
    got = scope(texts, [_issue(1), _issue(31), *plain, _worked(n, state, merged)], epics=epics)
    dep = got.dep("product#30 L1" if place == "index" else "a#L1")
    if place in ("itself", "index") and state == "open":
        assert dep.state == "blocking" and dep.owes == ()
        return
    assert dep.state == "satisfied"
    titled = {ini.issue.number: ini.title for ini in got.found if ini.issue is not None}
    lead = {"child": f"{titled.get(20)}, product#21: ",
            "grandchild": f"{titled.get(21)}, product#22: "}.get(place, "")  # fmt: skip
    owes = "its work still owes verification: "
    want = {
        "held": (f"{owes}{lead}gate:tester is still owed (#{100 + n})",),
        "walk": (f"{owes}{lead}it awaits its live walk",),
        "unrecorded": (f"{lead}whether a post-merge check was asked for is not recorded",),
    }.get(merged, ())
    assert dep.owes == want


def test_p2_r18_an_issue_on_no_card_owes_what_its_batch_s_pull_request_holds() -> None:
    link = _link("L1", "needs", "S1", True, "#20", "S2", "#22")
    epics = {f"{REPO}#30": _index("i30", [("S1", 31, [])], [link])}
    pr = PullRequest(
        repo=REPO, number=140, title="PR", state="MERGED", is_draft=False,
        url=f"https://github.com/{REPO}/pull/140", head_ref="feat/batch-b1",
        labels=["gate:tester"], author=VIEWER, cross_repo=False,
        created_at="2026-12-20T10:00:00Z",
    )  # fmt: skip
    batch = Batch(
        id="b1", title="b1", ids=["product#22"],
        events=[DispatchEvent(kind="dispatch", at=datetime(2026, 12, 19, tzinfo=UTC),
                              runner="r", handle="h", branch="feat/batch-b1")],
    )  # fmt: skip
    got = scope(None, [_issue(31), _issue(22, "closed")], epics=epics, batches=(batch,),
                batch_prs=(pr,))  # fmt: skip
    dep = got.dep("product#30 L1")
    assert dep.state == "satisfied"
    assert dep.owes == ("its work still owes verification: gate:tester is still owed (#140)",)


def test_p2_r18_work_nested_below_an_epic_with_no_card_is_asked_too() -> None:
    """Chart c names #20 but joins nothing: another epic's index carries its slug. What c
    lists is nested below #20 all the same."""
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"), "b": _one(s1="#20"),
             "c": _one(s1="#21", issue="#20")}  # fmt: skip
    gated = _issue(21, "closed", prs=(_gated(121, ["gate:tester"]),))
    epics = {f"{REPO}#200": _index("c", [("S1", None, [])], [])}
    got = scope(texts, [_issue(1), _issue(20, "closed"), _issue(200), gated], epics=epics)
    assert all(ini.issue is None or ini.issue.number != 20 for ini in got.found), "no card"
    assert got.dep("a#L1").owes == (
        "its work still owes verification: product#20, product#21: gate:tester is still owed "
        "(#121)",
    )


# -------------------------------------------------------- the third fix check (p2-r18, r23, r24)

HOLDINGS = (
    "joined chart",
    "ambiguous charts",
    "index",
    "ambiguous charts, index",
    "native children",
)
"""What lists #21 below #20: its chart, two charts that both name it, its published index (its
rows alone, beside two charts that name it and list other work), or its native child list
alone."""


@pytest.mark.parametrize("ranked", [False, True], ids=["no-card", "card"])
@pytest.mark.parametrize("held", HOLDINGS)
def test_p2_r18_what_is_nested_below_an_issue_is_one_set_card_or_not(
    held: str, ranked: bool
) -> None:
    """a#S1 needs b#S1, closed #20; whatever lists #21 below #20, what #21 owes is said."""
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"), "b": _one(s1="#20")}
    if held in ("joined chart", "ambiguous charts"):
        texts["c"] = _one(s1="#21", issue="#20")
    if held.startswith("ambiguous charts"):
        texts["d"] = _one(s1="#22", issue="#20")
    if held == "ambiguous charts, index":
        texts["c"] = _one(s1="#23", issue="#20")
    with_index = held in ("index", "ambiguous charts, index")
    epics = {f"{REPO}#20": _index("e20", [("S1", 21, [])], [])} if with_index else None
    epic = _issue(20, "closed")
    if held == "native children":
        epic = epic.model_copy(update={"native": NativeParent(
            state="closed", complete=True, children={f"{REPO}#21": "open"})})  # fmt: skip
    gated = _issue(21, prs=(_gated(121, ["gate:tester"]),))
    got = scope(texts, [_issue(1), epic, gated, _issue(22), _issue(23)], epics=epics,
                features=({"epic": "product#20"},) if ranked else ())  # fmt: skip
    dep = got.dep("a#L1")
    assert dep.state == "satisfied"
    assert len(dep.owes) == 1 and dep.owes[0].startswith("its work still owes verification: ")
    assert dep.owes[0].endswith("product#21: gate:tester is still owed (#121)"), dep.owes


def test_p2_r18_the_walk_below_a_prerequisite_does_not_depend_on_depth() -> None:
    """3,000 epics nested in one chain, each the native parent of the next: the last one's
    held gate is said, and the page is built."""
    chain = [
        _issue(n, "closed").model_copy(update={"native": NativeParent(
            state="closed", complete=True, children={f"{REPO}#{n + 1}": "closed"})})
        for n in range(1000, 4000)
    ]  # fmt: skip
    last = _issue(4000, "closed", prs=(_gated(4100, ["gate:tester"]),))
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"), "b": _one(s1="#1000")}
    got = scope(texts, [_issue(1), *chain, last])
    [owes] = got.dep("a#L1").owes
    assert owes.endswith("product#3999, product#4000: gate:tester is still owed (#4100)"), owes


@pytest.mark.parametrize(
    ("work", "finished"),
    [("closed", True), ("held", False), ("open", False), ("not collected", False)],
)
def test_p2_r23_finished_is_asked_of_the_work_a_card_has_no_workstream_of(
    work: str, finished: bool
) -> None:
    """Charts a and b both name #10, so a's card has no workstreams; a#S1 is #9 and needs c#S1.
    Whether #9 is finished is read from the issue as a closed member is: closed with nothing
    owed, finished; closed with a gate held, open or not collected, not."""
    texts = {"a": _one(_rows("needs | S1 | epic:c#S1 | x | D1"), s1="#9", issue="#10"),
             "b": _one(s1="#8", issue="#10"), "c": _one(s1="#3")}  # fmt: skip
    nine = {"closed": [_issue(9, "closed")], "open": [_issue(9)], "not collected": [],
            "held": [_issue(9, "closed", prs=(_gated(109, ["gate:tester"]),))]}[work]  # fmt: skip
    got = scope(texts, [*nine, _issue(3), _issue(8), _issue(10)])
    a, c = got.card("a"), got.card("c")
    assert ([d.link for _, d in a.finished] == ["a#L1"]) == finished
    assert ("waiting" in a.values()) != finished
    assert bool(c.impact.waiting) != finished and ("waited-on" in c.values()) != finished


MODES: dict[str, dict[str, tuple[str, ...]]] = {
    "known": {},
    "limited": {"elsewhere": ("chart x of team/product (why)",)},
    "not known": {"unknown": ("its links were not collected",)},
}
"""Whether a card's claims of none are plain, limited by what was not read, or not known."""
LINE_NONE = "No unfinished workstream of another initiative waits on its work"
LINE_ONE = "1 unfinished workstream of another initiative waits on its work, 1 directly, of X"
LINE_TWO = "2 unfinished workstreams of other initiatives wait on its work, 1 directly, of X"
LINE_LIMIT = "; not read: chart x of team/product (why)."
LINES = {
    ("known", 0, 0): f"{LINE_NONE}.",
    ("known", 0, 1): f"{LINE_NONE}; 1 more may, through a link of unknown state.",
    ("known", 0, 2): f"{LINE_NONE}; 2 more may, through a link of unknown state.",
    ("limited", 0, 0): f"{LINE_NONE} in the charts that were read{LINE_LIMIT}",
    ("limited", 0, 1): f"{LINE_NONE} in the charts that were read; 1 more may, through a link of "
    f"unknown state{LINE_LIMIT}",
    ("limited", 0, 2): f"{LINE_NONE} in the charts that were read; 2 more may, through a link of "
    f"unknown state{LINE_LIMIT}",
    ("not known", 0, 0): "Not known: its links were not collected.",
    ("not known", 0, 1): "Not known: its links were not collected. 1 unfinished workstream of "
    "another initiative may wait on its work, through a link of unknown state.",
    ("not known", 0, 2): "Not known: its links were not collected. 2 unfinished workstreams of "
    "other initiatives may wait on its work, through a link of unknown state.",
    **{
        (mode, n, m): f"{LINE_ONE if n == 1 else LINE_TWO}"
        + (f"; {m} more may, through a link of unknown state." if m else ".")
        for mode in MODES for n in (1, 2) for m in (0, 1, 2)
    },
}  # fmt: skip
"""The first part of a card's impact line, by its claims, what waits (0, 1, 2) and what may
wait only through a link of unknown state (0, 1, 2): each a sentence that stands alone."""
OWN_WORK = {
    (0, 0): "",
    (1, 0): " 1 of its own workstreams waits on others of its own.",
    (0, 1): " 1 of its own workstreams may wait on others of its own, through a link of unknown "
    "state.",
    (2, 1): " 2 of its own workstreams wait on others of its own; 1 more may, through a link of "
    "unknown state.",
}
"""What the line adds of its own work waiting on its own, known and through unknown links."""


@pytest.mark.parametrize("own", list(OWN_WORK), ids=lambda o: f"own{o[0]}-may{o[1]}")
@pytest.mark.parametrize(("mode", "n", "m"), list(LINES))
def test_p2_r24_every_impact_sentence_stands_alone(
    mode: str, n: int, m: int, own: tuple[int, int]
) -> None:
    ends = [End(f"k{i}", f"w{i}", (f"k{i}",)) for i in range(4)]
    impact = Impact(
        tuple(Reached(ends[i], i == 0) for i in range(n)),
        tuple(Reached(ends[2 + i], True) for i in range(m)),
        ("initiative-x",) if n else (), *own,
    )  # fmt: skip
    overview = (scope(fleet(), OPEN).links.deps[0],)  # a link, so the card shows the line
    card = Card(impact=impact, overview=overview, **MODES[mode])  # type: ignore[arg-type]
    page = render_dependencies(card, "a", lambda b: b, lambda e: e.label, lambda a: "X")
    line = re.search(r'<p class="impact">(.*?)</p>', page, re.S)
    assert line and _text(line[1]) == LINES[mode, n, m] + OWN_WORK[own]


def test_p2_r18_an_index_on_no_card_gives_what_is_nested_below_its_epic() -> None:
    """#20 is an epic of a repo outside the scope, so no card holds it; its published index
    alone lists #21, whose gate is still held."""
    texts = {"a": _one(_rows("needs | S1 | epic:b#S1 | x | D1"), s1="#1"),
             "b": _one(s1=f"{OTHER}#20")}  # fmt: skip
    pr = PullRequest(
        repo=OTHER, number=121, title="PR", state="MERGED", is_draft=False,
        url=f"https://github.com/{OTHER}/pull/121", labels=["gate:tester"],
    )  # fmt: skip
    epics = {f"{OTHER}#20": _index("e20", [("S1", 21, [])], [])}
    got = scope(texts, [_issue(1), _issue(20, "closed", repo=OTHER),
                        _issue(21, "closed", repo=OTHER, prs=(pr,))], epics=epics)  # fmt: skip
    assert all(ini.issue is None or ini.issue.number != 20 for ini in got.found), "no card"
    [owes] = got.dep("a#L1").owes
    assert owes.endswith(f"{OTHER}#21: gate:tester is still owed (#121)"), owes
