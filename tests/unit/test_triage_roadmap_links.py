"""What each initiative waits on and what waits on it (spec 2027-01-batch-roadmap-lifecycle
R9-R14, R17): `fr.triage.roadmap_links.dependencies` over charts, published indexes and the
facts, and the walk of downstream impact (R12)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest
from fr.epic.links import UNREAD_SPECS, Charts, charts_from, held
from fr.epic.speclink import SpecLink, UnreadSpec
from fr.triage.charts import NO_CLONE, RepoCharts
from fr.triage.epics import EpicRelationships, FactStates
from fr.triage.lifecycle import workstreams
from fr.triage.model import (
    Batch,
    EpicIndex,
    EpicLink,
    EpicSubFeature,
    Facts,
    Issue,
    Judgements,
    PullRequest,
)
from fr.triage.roadmap import Initiative, initiatives
from fr.triage.roadmap_links import (
    NO_ISSUE,
    UNDISCLOSED,
    Card,
    Dep,
    Graph,
    Links,
    dependencies,
)

from tests.unit.epic_helpers import EPIC, charted

REPO = "team/product"
OTHER = "team/tools"
AT = "2027-01-01T10:00:00+00:00"
BRANCH = "2026-12-30T09:00:00+00:00"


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


def _issue(n: int, state: str = "open", repo: str = REPO, prs: tuple[PullRequest, ...] = ()) -> Issue:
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
    **read: object,
) -> Scope:
    """*texts* the charts of REPO at its branch, `None` for a repo with no clone; *issues*
    states by number, or the issues; *epics* the published indexes by `owner/repo#n`."""
    listed = [_issue(n, s) for n, s in issues.items()] if isinstance(issues, dict) else issues
    facts = Facts(
        scope=REPO, kind="repo" if len(repos) == 1 else "group", collected_at=AT,
        repos=list(repos), issues=listed, epics=epics or {},
    )  # fmt: skip
    charts = {repo: RepoCharts(unread=NO_CLONE) for repo in repos}
    if texts is not None:
        charts[REPO] = RepoCharts(_read(texts, **read), BRANCH)  # type: ignore[arg-type]
    judged = Judgements.model_validate(
        {"schema": 23, "tiers": [{"n": 1, "title": "Now"}],
         "issues": {k: {"tier": 1} for b in batches for k in b.ids},
         "features": [{"rank": 1, "title": "Entry", **f} for f in features],
         "batches": [b.model_dump(mode="json") for b in batches]}
    )  # fmt: skip
    found = initiatives(facts, judged, charts)
    return Scope(
        facts, found, dependencies(found, facts, charts, workstreams(found, facts, charts)), charts
    )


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
    assert "suggested" in got.card("triage").values() and "suggested" in got.card("observe").values()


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
    assert [d.prerequisite.label for d in triage.related] == ["#1730"]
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
    assert dep.state == "satisfied" and "gate:tester is still owed (#122)" in dep.owes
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


# ------------------------------------------------------------ over indexes (R11, R13)


def _index(slug: str, rows: list[tuple[str, int | None, list[str]]], links: list[dict]) -> EpicIndex:  # type: ignore[type-arg]
    return EpicIndex(
        slug=slug,
        sub_features=[
            EpicSubFeature(id=sid, issue=f"#{n}" if n else None, needs=needs) for sid, n, needs in rows
        ],
        links=[EpicLink.model_validate(link) for link in links],
    )  # fmt: skip


def _link(lid: str, kind: str, source: str | None, binding: bool, epic: str | None = None,
          child: str | None = None, issue: str | None = None) -> dict:  # type: ignore[type-arg]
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
        "initiative-product-b", "initiative-product-c", "initiative-product-i"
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
